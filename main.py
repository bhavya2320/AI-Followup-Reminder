"""Uvicorn entry point: uvicorn main:app --reload"""

from ai_followup_reminder.api import create_app

app = create_app()