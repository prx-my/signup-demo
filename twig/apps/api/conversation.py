"""The one handoff point: every channel delivers messages here.

Unlinked chat accounts can only link (send the code from /connect). For linked ones the
brain (opencode, gates, Flagsmith) replaces the echo below.
"""

import re

from channels import Message, whatsapp
from db import DB

CODE = re.compile(r"\b[A-HJ-NP-Z2-9]{6}\b")  # same alphabet as whatsapp.CODE_ALPHABET


async def handle(db: DB, msg: Message, connect_url: str) -> None:
    send = {"whatsapp": whatsapp.send}[msg.channel]  # looked up at call time: whatsapp imports this module
    user = db.chat_user(msg.channel, msg.user)

    if not user:
        # ordinary words can look like codes ("PLEASE"), so try each candidate
        email = next((e for c in CODE.findall(msg.text.upper()) if (e := db.claim_link_code(c, msg.channel, msg.user))), None)
        if email:
            await send(msg.user, f"Linked to {email}. Tell me what you want to test on your site.")
        else:
            await send(msg.user, f"Hi! To use Twigs here, open {connect_url} and tap Connect WhatsApp.")
        return

    if msg.button:
        reply = f"You tapped: {msg.text} ({msg.button})"
    else:
        reply = f"Twigs got: {msg.text}" if msg.text else "I can only read text for now."
    await send(msg.user, reply, buttons=[("approve", "Approve"), ("reject", "Reject")])
