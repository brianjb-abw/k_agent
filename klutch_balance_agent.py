"""
Klutch balance-check agent
---------------------------
A minimal "agent loop": Claude is given one tool (check_klutch_balance),
decides to call it, reads the result, and writes a short email-ready message.
The script then sends that message via SMTP (e.g. Gmail).

Run this twice a day with cron (see bottom of file for a cron example).

Environment variables required (set these in your shell, a .env file, or
your OS's task scheduler environment):
    ANTHROPIC_API_KEY
    KLUTCH_API_KEY            (or however your Klutch app authenticates)
    SMTP_HOST                  e.g. "smtp.gmail.com"
    SMTP_PORT                  e.g. 587
    SMTP_USERNAME               your email address
    SMTP_APP_PASSWORD           an app password, NOT your regular password
    EMAIL_TO                    where the report should be sent (can be same as SMTP_USERNAME)

Install dependencies:
    pip install anthropic --break-system-packages
    # smtplib and email are part of the Python standard library — no extra install needed
"""

import os
import json
import smtplib
from email.mime.text import MIMEText
import anthropic

# ---- Config ----
LOW_BALANCE_THRESHOLD = 50.00  # dollars — tweak to whatever "getting low" means to you

# ---- 1. The tool: wraps your existing Klutch API call ----
def check_klutch_balance() -> dict:
    """
    Replace the body of this function with your actual Klutch API call.
    Return a plain dict — Claude will read whatever you put here.
    """
    # Example placeholder — swap in your real request:
    # import requests
    # resp = requests.get(
    #     "https://api.klutch.com/v1/cards/<card_id>/balance",
    #     headers={"Authorization": f"Bearer {os.environ['KLUTCH_API_KEY']}"},
    # )
    # data = resp.json()
    # return {"balance": data["balance"], "limit": data["limit"]}

    raise NotImplementedError("Wire this up to your real Klutch API call")


TOOLS = [
    {
        "name": "check_klutch_balance",
        "description": "Returns the current balance and limit on the Klutch virtual card.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    }
]


def run_tool(name: str, tool_input: dict) -> dict:
    if name == "check_klutch_balance":
        return check_klutch_balance()
    raise ValueError(f"Unknown tool: {name}")


# ---- 2. The agent loop ----
def get_balance_report() -> str:
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env

    messages = [
        {
            "role": "user",
            "content": (
                "Check my Klutch balance. Reply with a short, friendly email body "
                "(2-4 sentences) reporting the balance. If it's below "
                f"${LOW_BALANCE_THRESHOLD:.2f}, add a brief low-balance warning."
            ),
        }
    ]

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=300,
        tools=TOOLS,
        messages=messages,
    )

    # Loop until Claude stops asking for tools and gives a final text answer
    while response.stop_reason == "tool_use":
        messages.append({"role": "assistant", "content": response.content})

        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                result = run_tool(block.name, block.input)
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result),
                    }
                )

        messages.append({"role": "user", "content": tool_results})

        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=300,
            tools=TOOLS,
            messages=messages,
        )

    # Extract final text
    final_text = "".join(b.text for b in response.content if b.type == "text")
    return final_text.strip()


# ---- 3. Send the email ----
def send_email(message: str) -> None:
    msg = MIMEText(message)
    msg["Subject"] = "Klutch balance check"
    msg["From"] = os.environ["SMTP_USERNAME"]
    msg["To"] = os.environ["EMAIL_TO"]

    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ["SMTP_PORT"])) as server:
        server.starttls()
        server.login(os.environ["SMTP_USERNAME"], os.environ["SMTP_APP_PASSWORD"])
        server.send_message(msg)


if __name__ == "__main__":
    report = get_balance_report()
    print(report)  # also useful for cron logs
    send_email(report)


# ---- Scheduling (cron example, Mac/Linux) ----
# Run `crontab -e` and add two lines, e.g. for 8am and 6pm:
#
# 0 8  * * * cd /path/to/script && /usr/bin/python3 klutch_balance_agent.py >> agent.log 2>&1
# 0 18 * * * cd /path/to/script && /usr/bin/python3 klutch_balance_agent.py >> agent.log 2>&1
#
# Make sure ANTHROPIC_API_KEY, KLUTCH_API_KEY, SMTP_* etc. are available
# to cron's environment — cron doesn't load your shell's .bashrc/.zshrc,
# so either export them at the top of the crontab or load a .env file
# inside the script (e.g. with python-dotenv).
