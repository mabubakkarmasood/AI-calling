"""Schemas for per-catalog search dictionary."""
from pydantic import BaseModel, Field


class CatalogDictionaryConfig(BaseModel):
    sell_keywords: list[str] = Field(default_factory=list)
    except_keywords: list[str] = Field(default_factory=list)


class CatalogDictionaryResponse(BaseModel):
    catalog_id: str
    dictionary: CatalogDictionaryConfig
    configured: bool = False


class CatalogDictionaryUpdate(BaseModel):
    sell_keywords: list[str] | None = None
    except_keywords: list[str] | None = None


class CatalogCacheRebuildResponse(BaseModel):
    catalog_id: str
    queued: bool
    message: str
