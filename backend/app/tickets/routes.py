from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import Uuid, insert, literal, select, update

from app.auth.dependencies import CurrentUser, Db, require_roles
from app.db.models import Ticket, TicketMessage, User, UserRole
from app.tickets.schemas import (
    MessageCreate,
    MessageResponse,
    TicketCreate,
    TicketDetailResponse,
    TicketResponse,
    TicketStatusUpdate,
)

router = APIRouter(prefix="/api/tickets", tags=["tickets"])
admin_router = APIRouter(prefix="/api/admin/tickets", tags=["admin"])


def visible_tickets(user: User):
    query = select(Ticket)
    if user.role != UserRole.ADMIN:
        query = query.where(Ticket.owner_id == user.id)
    return query


@router.post("", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_ticket(data: TicketCreate, user: CurrentUser, db: Db) -> Ticket:
    ticket = Ticket(owner_id=user.id, subject=data.subject, description=data.description)
    # End the authentication read transaction before acquiring SQLite's write lock.
    db.rollback()
    db.add(ticket)
    db.commit()
    return ticket


@router.get("", response_model=list[TicketResponse])
def list_tickets(user: CurrentUser, db: Db) -> list[Ticket]:
    query = visible_tickets(user).order_by(Ticket.created_at.desc(), Ticket.id.desc())
    return list(db.scalars(query))


@router.get("/{ticket_id}", response_model=TicketDetailResponse)
def get_ticket(ticket_id: UUID, user: CurrentUser, db: Db) -> TicketDetailResponse:
    ticket = db.scalar(visible_tickets(user).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    messages = db.scalars(
        select(TicketMessage)
        .where(TicketMessage.ticket_id == ticket.id)
        .order_by(TicketMessage.created_at, TicketMessage.id)
    )
    return TicketDetailResponse(
        **TicketResponse.model_validate(ticket).model_dump(),
        messages=[MessageResponse.model_validate(message) for message in messages],
    )


@admin_router.patch(
    "/{ticket_id}/status",
    response_model=TicketResponse,
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)
def update_ticket_status(ticket_id: UUID, data: TicketStatusUpdate, db: Db) -> Ticket:
    # End the authentication read transaction before acquiring SQLite's write lock.
    db.rollback()
    ticket = db.scalar(
        update(Ticket).where(Ticket.id == ticket_id).values(status=data.status).returning(Ticket)
    )
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    db.commit()
    return ticket


@router.post(
    "/{ticket_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_message(ticket_id: UUID, data: MessageCreate, user: CurrentUser, db: Db) -> TicketMessage:
    source = (
        visible_tickets(user)
        .where(Ticket.id == ticket_id)
        .with_only_columns(Ticket.id, literal(user.id, type_=Uuid()), literal(data.body))
    )
    statement = (
        insert(TicketMessage)
        .from_select(["ticket_id", "author_id", "body"], source)
        .returning(TicketMessage)
    )
    # Select an authorized ticket and insert its message in the same statement.
    db.rollback()
    message = db.scalar(statement)
    if message is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    db.commit()
    return message
