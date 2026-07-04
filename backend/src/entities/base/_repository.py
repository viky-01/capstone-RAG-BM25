from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional, Type, TypeVar

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    Integer,
    Numeric,
    String,
    Text,
    and_,
    asc,
    cast,
    desc,
    func,
    or_,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.future import select
from sqlalchemy.sql import Select

from src.configs import DatabaseConfig

from ._model import BaseModel_

ModelT = TypeVar("ModelT", bound=BaseModel_)

from loguru import logger


class BaseRepository:
    def __init__(self, model: Type[ModelT]):
        self.model = model

    def _prepare_filter_by(self, filter_by: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        column_names = [c.key for c in self.model.__table__.columns]
        sanitized_filter = {
            k: v
            for k, v in (filter_by or {}).items()
            if k in column_names
            and not k.endswith("__in")
            and not k.endswith("__isnull")
            and not k.endswith("__gte")
            and not k.endswith("__lte")
            and ","
            not in str(v)  # comma-separated values handled by _prepare_in_filters
        }
        return self._convert_filter_by(sanitized_filter)

    def _prepare_in_filters(self, filter_by: Optional[Dict[str, Any]]) -> List[Any]:
        column_names = [c.key for c in self.model.__table__.columns]
        predicates = []
        for k, v in (filter_by or {}).items():
            if k.endswith("__in"):
                col_name = k[:-4]
                if col_name not in column_names:
                    continue
                raw_values = [val.strip() for val in str(v).split(",") if val.strip()]
                if raw_values:
                    col_type = self.model.__table__.columns[col_name].type
                    if isinstance(col_type, (BigInteger, Integer)):
                        values = [int(x) for x in raw_values if x.isdigit()]
                    else:
                        values = raw_values
                    if values:
                        predicates.append(getattr(self.model, col_name).in_(values))
            elif k in column_names and "," in str(v):
                raw_values = [val.strip() for val in str(v).split(",") if val.strip()]
                if raw_values:
                    col_type = self.model.__table__.columns[k].type
                    if isinstance(col_type, (BigInteger, Integer)):
                        values = [int(x) for x in raw_values if x.isdigit()]
                    else:
                        values = raw_values
                    if values:
                        predicates.append(getattr(self.model, k).in_(values))
            elif k.endswith("__isnull"):
                col_name = k[:-8]
                if col_name not in column_names:
                    continue
                col = getattr(self.model, col_name)
                if str(v) in ("1", "true", "True"):
                    predicates.append(or_(col.is_(None), col == ""))
                else:
                    predicates.append(and_(col.isnot(None), col != ""))
            elif k.endswith("__gte"):
                col_name = k[:-5]
                if col_name not in column_names:
                    continue
                col = getattr(self.model, col_name)
                col_type = self.model.__table__.columns[col_name].type
                if isinstance(col_type, Date):
                    from datetime import datetime as dt

                    predicates.append(col >= dt.strptime(str(v), "%Y-%m-%d").date())
                else:
                    predicates.append(col >= v)
            elif k.endswith("__lte"):
                col_name = k[:-5]
                if col_name not in column_names:
                    continue
                col = getattr(self.model, col_name)
                col_type = self.model.__table__.columns[col_name].type
                if isinstance(col_type, Date):
                    from datetime import datetime as dt

                    predicates.append(col <= dt.strptime(str(v), "%Y-%m-%d").date())
                else:
                    predicates.append(col <= v)
        return predicates

    def _convert_filter_by(self, filter_by: Dict[str, Any]) -> Dict[str, Any]:
        converted = {}
        for k, v in filter_by.items():
            column = self.model.__table__.columns[k]
            col_type = column.type
            if isinstance(col_type, (BigInteger, Integer)):
                try:
                    converted[k] = int(v)
                except (ValueError, TypeError):
                    raise ValueError(f"Invalid integer value for {k}: {v}")
            elif isinstance(col_type, (String, Text)):
                converted[k] = str(v)
            elif isinstance(col_type, Numeric):
                try:
                    converted[k] = float(v)
                except ValueError:
                    raise ValueError(f"Invalid numeric value for {k}: {v}")
            elif isinstance(col_type, Date):
                from datetime import datetime

                try:
                    converted[k] = datetime.strptime(str(v), "%Y-%m-%d").date()
                except ValueError:
                    raise ValueError(f"Invalid date value for {k}: {v}")
            elif isinstance(col_type, Boolean):
                converted[k] = str(v).lower() in ("1", "true")
            elif isinstance(col_type, JSON):
                import json

                try:
                    converted[k] = json.loads(str(v))
                except json.JSONDecodeError:
                    raise ValueError(f"Invalid JSON value for {k}: {v}")
            else:
                converted[k] = v
        return converted

    def _normalize_search_pattern(self, search: str | None) -> str | None:
        if search is None:
            return None
        value = str(search).strip()
        if not value:
            return None
        if "%" in value or "_" in value:
            return value
        return f"%{value}%"

    def _build_search_predicates(self, search_pattern: str) -> list[Any]:
        searchable = self.model.__searchable_fields__
        if searchable:
            return [
                cast(self.model.__table__.columns[name], String).ilike(search_pattern)
                for name in searchable
                if name in self.model.__table__.columns
            ]
        return [
            column.ilike(search_pattern)
            for column in self.model.__table__.columns
            if isinstance(column.type, (String, Text))
        ]

    @asynccontextmanager
    async def get_session(self):
        async with DatabaseConfig.async_session() as session:
            yield session

    async def create(self, object: ModelT):
        async with self.get_session() as session:
            session.add(object)
            await session.commit()
            await session.refresh(object)
            return object

    def _build_base_query(
        self,
        filter_by: Optional[Dict[str, Any]] = None,
        search: str | None = None,
    ) -> tuple[Dict[str, Any], List[Any], str | None]:
        in_predicates = self._prepare_in_filters(filter_by)
        sanitized_filter = self._prepare_filter_by(filter_by)
        search_pattern = self._normalize_search_pattern(search)
        return sanitized_filter, in_predicates, search_pattern

    def _apply_predicates(
        self,
        query: Select[Any],
        in_predicates: List[Any],
        search_pattern: str | None,
    ) -> Select[Any]:
        if in_predicates:
            query = query.where(and_(*in_predicates))
        if search_pattern:
            query = query.where(or_(*self._build_search_predicates(search_pattern)))
        return query

    async def list(
        self,
        page: int = 1,
        page_size: int = 10,
        order_by: Optional[List[str]] = None,
        filter_by: Optional[Dict[str, Any]] = None,
        search: str | None = None,
    ):
        column_names = [c.key for c in self.model.__table__.columns]
        sanitized_filter, in_predicates, search_pattern = self._build_base_query(
            filter_by, search
        )
        order_by = [
            field for field in (order_by or []) if field.lstrip("-") in column_names
        ]
        offset: int = (page - 1) * page_size
        async with self.get_session() as session:
            query: Select[Any] = select(self.model).filter_by(**sanitized_filter)
            query = self._apply_predicates(query, in_predicates, search_pattern)
            query = query.offset(offset).limit(page_size)
            for field in order_by:
                if field.startswith("-"):
                    query = query.order_by(desc(getattr(self.model, field[1:])))
                else:
                    query = query.order_by(asc(getattr(self.model, field)))
            result = await session.execute(query)
            return [item for item in result.scalars().unique().all()]

    async def list_with_count(
        self,
        page: int = 1,
        page_size: int = 10,
        order_by: Optional[List[str]] = None,
        filter_by: Optional[Dict[str, Any]] = None,
        search: str | None = None,
    ) -> tuple[list, int]:
        column_names = [c.key for c in self.model.__table__.columns]
        sanitized_filter, in_predicates, search_pattern = self._build_base_query(
            filter_by, search
        )
        order_by = [
            field for field in (order_by or []) if field.lstrip("-") in column_names
        ]
        offset: int = (page - 1) * page_size
        async with self.get_session() as session:
            list_query: Select[Any] = select(self.model).filter_by(**sanitized_filter)
            list_query = self._apply_predicates(
                list_query, in_predicates, search_pattern
            )
            list_query = list_query.offset(offset).limit(page_size)
            for field in order_by:
                if field.startswith("-"):
                    list_query = list_query.order_by(
                        desc(getattr(self.model, field[1:]))
                    )
                else:
                    list_query = list_query.order_by(asc(getattr(self.model, field)))

            count_query: Select[Any] = (
                select(func.count())
                .select_from(self.model)
                .filter_by(**sanitized_filter)
            )
            count_query = self._apply_predicates(
                count_query, in_predicates, search_pattern
            )

            list_result = await session.execute(list_query)
            count_result = await session.execute(count_query)
            return (
                [item for item in list_result.scalars().unique().all()],
                count_result.scalar_one() or 0,
            )

    async def get(self, id: int):
        async with self.get_session() as session:
            result = await session.get(self.model, id)
            return result

    async def patch(self, id: int, **kwargs: Dict[str, Any]):
        async with self.get_session() as session:
            instance = await session.get(self.model, id)
            if not instance:
                raise SQLAlchemyError(f"{self.model.__name__} not found with id {id}")
            column_names = [c.key for c in self.model.__table__.columns]
            for key, value in kwargs.items():
                if key not in column_names:
                    raise SQLAlchemyError(f"Invalid field: {key}")
                setattr(instance, key, value)
            await session.commit()
            await session.refresh(instance)
            return instance

    async def delete(self, id: int):
        async with self.get_session() as session:
            instance = await session.get(self.model, id)
            if not instance:
                raise SQLAlchemyError(f"{self.model.__name__} not found with id {id}")
            await session.delete(instance)
            await session.commit()

    async def count(
        self,
        filter_by: Optional[Dict[str, Any]] = None,
        search: str | None = None,
    ):
        in_predicates = self._prepare_in_filters(filter_by)
        filter_by = self._prepare_filter_by(filter_by)
        search_pattern = self._normalize_search_pattern(search)
        async with self.get_session() as session:
            query: Select[Any] = (
                select(func.count()).select_from(self.model).filter_by(**filter_by)
            )
            if in_predicates:
                query = query.where(and_(*in_predicates))
            if search_pattern:
                query = query.where(or_(*self._build_search_predicates(search_pattern)))
            result = await session.execute(query)
            return result.scalar_one() or 0

    async def execute(self, query: Any):
        async with self.get_session() as session:
            result = await session.execute(query)
            return result
