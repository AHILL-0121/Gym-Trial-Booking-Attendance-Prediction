from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import get_client_ip, rate_limiter
from app.schemas.schemas import ChatbotMessageRequest, ChatbotResponse
from app.services.chatbot_service import chatbot_service

router = APIRouter(prefix="/chatbot", tags=["Chatbot"])


@router.get("/status", response_model=ChatbotResponse)
def get_chatbot_status():
    reply = chatbot_service.get_status()
    return ChatbotResponse(
        available=reply.available,
        provider=reply.provider,
        status=reply.status,
        message=reply.message,
    )


@router.post("/message", response_model=ChatbotResponse)
def send_chatbot_message(
    payload: ChatbotMessageRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"chatbot:{get_client_ip(request)}", limit=30)
    history = [m.model_dump() for m in payload.history] if payload.history else None
    reply = chatbot_service.send_message(payload.message, history=history, db=db)
    return ChatbotResponse(
        available=reply.available,
        provider=reply.provider,
        status=reply.status,
        message=reply.message,
    )
