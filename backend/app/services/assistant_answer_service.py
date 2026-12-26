from sqlalchemy.orm import Session

from app.schemas.assistant import (
    AssistantAnswerResponse,
    AssistantAnswerSource,
)
from app.services.assistant_retrieval_service import AssistantRetrievalService
from app.services.llm_service import GeminiAnswerClient


class AssistantAnswerService:
    NOT_AVAILABLE_ANSWER = "The information is not available in the uploaded documents."

    def __init__(
        self,
        db: Session,
        *,
        retrieval_service: AssistantRetrievalService | None = None,
        llm_client: GeminiAnswerClient | None = None,
    ):
        self.retrieval_service = retrieval_service or AssistantRetrievalService(db)
        self.llm_client = llm_client or GeminiAnswerClient()

    def answer(
        self,
        *,
        question: str,
        organization_id: int,
        assistant_id: int,
        limit: int,
    ) -> AssistantAnswerResponse:
        self.llm_client.validate_configuration()
        chunks = self.retrieval_service.retrieve(
            question=question,
            organization_id=organization_id,
            assistant_id=assistant_id,
            limit=limit,
        )
        if not chunks:
            return AssistantAnswerResponse(
                answer=self.NOT_AVAILABLE_ANSWER,
                sources=[],
            )

        answer = self.llm_client.generate_answer(question, chunks)
        sources = [
            AssistantAnswerSource(
                document_id=chunk.document_id,
                document_name=chunk.document_name,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                chunk_index=chunk.chunk_index,
                similarity=chunk.similarity,
            )
            for chunk in chunks
        ]
        return AssistantAnswerResponse(answer=answer, sources=sources)
