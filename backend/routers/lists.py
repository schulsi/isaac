"""Shared lists use the same permissions as the tasks they contain."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.database import get_db
from models.tasks import Task, TaskList
from services.permissions import require_create, require_delete, require_edit, require_view

router = APIRouter(prefix="/lists", tags=["Lists"])


class ListData(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    color: str = Field(default="#10b981", pattern="^#[0-9a-fA-F]{6}$")
    icon: str = Field(default="", max_length=64)


async def get_list(list_id: int, db: AsyncSession = Depends(get_db)):
    item = await db.get(TaskList, list_id)
    if item is None:
        raise HTTPException(404, "List not found")
    return item


@router.get("/", dependencies=[Depends(require_view("tasks"))])
async def list_all(db: AsyncSession = Depends(get_db)):
    return (await db.scalars(select(TaskList).order_by(TaskList.id))).all()


@router.post("/", dependencies=[Depends(require_create("tasks"))])
async def create(data: ListData, db: AsyncSession = Depends(get_db)):
    item = TaskList(**data.model_dump())
    db.add(item)
    await db.flush()
    return item


@router.patch("/{list_id}", dependencies=[Depends(require_edit("tasks"))])
async def edit(data: ListData, item: TaskList = Depends(get_list)):
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    return item


@router.delete("/{list_id}", dependencies=[Depends(require_delete("tasks"))])
async def delete(item: TaskList = Depends(get_list), db: AsyncSession = Depends(get_db)):
    await db.execute(update(Task).where(Task.list_id == item.id).values(list_id=None))
    await db.delete(item)
    return {"deleted": True}
