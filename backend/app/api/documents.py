from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.database import get_db
from app.models.user import User
from app.schemas.document import DocumentRead, DocumentUploadResponse
from app.repositories.assistant_repository import AssistantRepository
from app.repositories.document_repository import DocumentRepository
from app.repositories.organization_repository import OrganizationRepository
from app.services.document_ingestion_service import DocumentIngestionService, DocumentUploadError

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = DocumentIngestionService(db)
    try:
        document = service.create_document(user=current_user, file=file)
        return {"document": document}
    except DocumentUploadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("", response_model=list[DocumentRead])
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization = OrganizationRepository(db).get_by_user_id(current_user.id)
    if organization is None:
        return []
    assistant = AssistantRepository(db).get_by_organization_id(organization.id)
    if assistant is None:
        return []
    return DocumentRepository(db).list_by_assistant_id(assistant.id)
