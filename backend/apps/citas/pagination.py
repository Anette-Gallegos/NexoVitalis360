from rest_framework.pagination import PageNumberPagination


class PaginacionCitas(PageNumberPagination):
    """Server-side, máx. 25 filas en DOM (CLAUDE.md §1)."""

    page_size = 25
    max_page_size = 25


class PaginacionHorarios(PageNumberPagination):
    """La grilla de slots necesita más de 25 elementos por día/semana."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100
