from typing import Any, TypeVar
from uuid import UUID

from pydantic.main import BaseModel
from sqlalchemy import  insert, select, delete, Table, update, and_
from sqlalchemy.ext.asyncio import AsyncConnection

ModelType = TypeVar('ModelType', bound=BaseModel)


class BaseRepository:
    """Базовый репозиторий."""

    model: Table
    schema_class: type[ModelType]
    mutable_cols: set[str] | None = None


    def __init__(self):
        allowed_cols = set(self.model.c.keys()) - {'id'}

        if self.mutable_cols is None:
            self.mutable_cols = allowed_cols
        else:
            invalid_cols = self.mutable_cols - allowed_cols
            if invalid_cols:
                raise ValueError(
                    f'Invalid mutable columns: {sorted(invalid_cols)}'
                )
            self.mutable_cols = self.mutable_cols.copy()

    def from_row(self, row: Any) -> ModelType:
        return self.schema_class.model_validate(row._mapping)

    async def create(self, connection: AsyncConnection, **kwargs: Any) -> ModelType:
        """Создание объекта.

        Args:
            kwargs: Параметры для создания нового объекта.

        Returns:
            ModelType: Созданный объект.
        """
        statement = insert(self.model).values(**kwargs).returning(self.model)  # type: ignore
        model_data = await connection.execute(statement)  # type: ignore
        row = model_data.fetchone()
        return self.from_row(row)

    async def update_by_id(
        self,
        connection: AsyncConnection,
        record_id: UUID | str,
        additional_filters: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> ModelType | None:
        """Обновление объекта.

        Args:
            record_id (UUID): Идентификатор объекта для обновления.
            additional_filters (dict[str, Any] | None): Дополнительные условия фильтрации.
            **kwargs: Параметры для обновления объекта.  # noqa: RST210

        Returns:
            model: Обновленный объект.
        """
        if not kwargs:
            raise ValueError('No fields to update')

        forbidden_cols = set(kwargs) - self.mutable_cols
        if forbidden_cols:
            raise ValueError(
                f'Fields cannot be updated: {sorted(forbidden_cols)}'
            )

        where_conditions = [self.model.c.id == record_id]

        for key, value in (additional_filters or {}).items():
            if key not in self.model.c:
                raise ValueError(f'Unknown filter column: {key}')
            where_conditions.append(self.model.c[key] == value)

        # fmt: off
        statement = update(self.model).where(and_(
            *where_conditions
        )).values(**kwargs).returning(self.model)
        # fmt: on

        model_data = await connection.execute(statement)  # type: ignore
        row = model_data.one_or_none()

        return self.from_row(row) if row is not None else None

    async def get_one_by_id(self, connection: AsyncConnection, id: int | UUID) -> ModelType | None:
        query = select(self.model).where(self.model.c.id == id)
        result = await connection.execute(query)
        row = result.fetchone()
        if row is None:
            return None
        return self.from_row(row)

    async def delete_by_id(self, connection: AsyncConnection, id: int | UUID) -> bool:
        query = delete(self.model).where(self.model.c.id == id)
        result = await connection.execute(query)
        return result.rowcount == 1
