"""Repository-level Hybrid RAG search and codebase Q&A chat endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.entities import Conversation, Message, Repository, User
from app.schemas.schemas import ChatRequest, CodeSearchRequest
from app.security.deps import get_authorized_repository, get_current_user
from app.services.rag_service import rag_service

router = APIRouter(prefix="/api/rag", tags=["Codebase RAG & Chat"])


@router.post("/repositories/{repo_id}/search")
def semantic_code_search(
    payload: CodeSearchRequest,
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run hybrid semantic + BM25 + symbol + dependency-graph code search."""
    results = rag_service.hybrid_retrieve(
        db,
        repo.id,
        payload.query,
        top_k=payload.top_k,
        language=payload.language,
        symbol_type=payload.symbol_type,
        file_path_prefix=payload.file_path_prefix,
    )
    return {
        "query": payload.query,
        "count": len(results),
        "results": [
            {
                "chunk_id": r.chunk_id,
                "file_path": r.file_path,
                "language": r.language,
                "symbol_name": r.symbol_name,
                "symbol_type": r.symbol_type,
                "start_line": r.start_line,
                "end_line": r.end_line,
                "signature": r.signature,
                "score": r.score,
                "match_reasons": r.match_reasons,
                "calls": r.calls,
                "imports": r.imports,
                "chunk_text": r.chunk_text,
            }
            for r in results
        ],
    }


@router.post("/repositories/{repo_id}/chat")
def chat_with_codebase(
    payload: ChatRequest,
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Ask natural-language questions about the repository with file & line citations."""
    if payload.conversation_id:
        conv = (
            db.query(Conversation)
            .filter(
                Conversation.id == payload.conversation_id,
                Conversation.user_id == current_user.id,
                Conversation.repository_id == repo.id,
            )
            .first()
        )
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conv = Conversation(
            user_id=current_user.id,
            repository_id=repo.id,
            title=payload.question[:80],
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    user_msg = Message(conversation_id=conv.id, role="user", content=payload.question)
    db.add(user_msg)
    db.commit()

    rag_reply = rag_service.answer_codebase_question(
        db,
        repo.id,
        payload.question,
        requested_provider=payload.llm_provider,
        language=payload.language,
        top_k=payload.top_k,
    )

    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=rag_reply["answer"],
        citations_json=rag_reply["citations"],
        retrieval_metadata_json=rag_reply["retrieval_metadata"],
        latency_ms=rag_reply["latency_ms"],
        token_usage=rag_reply["token_usage"],
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    return {
        "conversation_id": conv.id,
        "message_id": assistant_msg.id,
        "answer": rag_reply["answer"],
        "citations": rag_reply["citations"],
        "provider": rag_reply["provider"],
        "model_name": rag_reply["model_name"],
        "latency_ms": rag_reply["latency_ms"],
        "token_usage": rag_reply["token_usage"],
    }


@router.get("/repositories/{repo_id}/conversations")
def list_conversations(
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List saved codebase chat conversations for a repository."""
    convs = (
        db.query(Conversation)
        .filter(
            Conversation.repository_id == repo.id,
            Conversation.user_id == current_user.id,
        )
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    result = []
    for c in convs:
        msgs = (
            db.query(Message)
            .filter(Message.conversation_id == c.id)
            .order_by(Message.created_at.asc())
            .all()
        )
        result.append(
            {
                "id": c.id,
                "title": c.title,
                "created_at": c.created_at,
                "messages": [
                    {
                        "id": m.id,
                        "role": m.role,
                        "content": m.content,
                        "citations": m.citations_json,
                        "latency_ms": m.latency_ms,
                        "created_at": m.created_at,
                    }
                    for m in msgs
                ],
            }
        )
    return result
