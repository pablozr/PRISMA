from functions.utils.utils import build_pagination, get_pagination_offset, service_response

from repositories.admin.admin_repository import (
    count_admin_projects,
    count_sync_run_failures,
    count_sync_runs,
    get_dashboard_metrics_row,
    list_admin_projects_paginated,
    list_sync_run_failures_paginated,
    list_sync_runs_paginated,
    update_admin_project_fields,
)
from repositories.user.user_repository import (
    acquire_admin_user_update_lock,
    count_users,
    get_user_role_status,
    list_users_paginated,
    lock_active_admin_ids,
    update_user_fields,
)
from schemas.admin import (
    AdminSyncRunErrorsListQuery,
    AdminSyncRunsListQuery,
    AdminProjectUpdateRequest,
    AdminProjectsListQuery,
    AdminUserUpdateRequest,
    AdminUsersListQuery,
)
from schemas.user.user import UserRole


async def get_dashboard_metrics(conn) -> dict:
    row = await get_dashboard_metrics_row(conn)
    return service_response(
        status=True,
        message="Métricas carregadas com sucesso.",
        data={
            "metrics": {
                "total_projects": int(row["total_projects"]) if row else 0,
                "inactive_projects": int(row["inactive_projects"]) if row else 0,
                "total_users": int(row["total_users"]) if row else 0,
                "active_users": int(row["active_users"]) if row else 0,
            }
        },
    )


async def list_users(conn, query: AdminUsersListQuery) -> dict:
    total = await count_users(conn, query.q)

    offset = get_pagination_offset(query.page, query.page_size)
    users = await list_users_paginated(conn, query.q, query.page_size, offset)

    return service_response(
        status=True,
        message="Usuários carregados com sucesso.",
        data={
            "users": users,
            "pagination": build_pagination(query.page, query.page_size, total),
        },
    )


async def update_user(conn, user_id: int, payload: AdminUserUpdateRequest, current_user_id: int) -> dict:
    if payload.role is None and payload.is_active is None:
        return service_response(status=False, message="Nenhum campo válido informado para atualização.")

    demotes = payload.role not in (None, UserRole.ADMIN)
    deactivates = payload.is_active is False
    if user_id == current_user_id:
        if demotes:
            return service_response(status=False, message="Você não pode remover o seu próprio perfil de administrador.")
        if deactivates:
            return service_response(status=False, message="Você não pode desativar a sua própria conta.")

    async with conn.transaction():
        # Serializa alterações de usuário feitas pelo admin para a checagem de "último admin" não ler dado velho.
        await acquire_admin_user_update_lock(conn)
        target = await get_user_role_status(conn, user_id)
        if not target:
            return service_response(status=False, message="Usuário não encontrado.")

        removes_admin = target["role"] == UserRole.ADMIN and target["is_active"] and (demotes or deactivates)
        if removes_admin:
            remaining = [i for i in await lock_active_admin_ids(conn) if i != user_id]
            if not remaining:
                return service_response(status=False, message="A alteração deixaria o sistema sem nenhum administrador ativo.")

        row = await update_user_fields(conn, user_id, payload.role, payload.is_active)

    if not row:
        return service_response(status=False, message="Usuário não encontrado.")

    return service_response(status=True, message="Usuário atualizado com sucesso.", data={"user": {**row}})


async def list_projects(conn, query: AdminProjectsListQuery) -> dict:
    total = await count_admin_projects(conn, query.q)

    offset = get_pagination_offset(query.page, query.page_size)
    projects = await list_admin_projects_paginated(conn, query.q, query.page_size, offset)

    return service_response(
        status=True,
        message="Projetos carregados com sucesso.",
        data={
            "projects": projects,
            "pagination": build_pagination(query.page, query.page_size, total),
        },
    )


async def update_project(conn, project_id: int, payload: AdminProjectUpdateRequest) -> dict:
    if payload.publication_status is None and payload.is_visible is None:
        return service_response(status=False, message="Nenhum campo válido informado para atualização.")

    row = await update_admin_project_fields(
        conn, project_id, payload.publication_status, payload.is_visible
    )

    if not row:
        return service_response(status=False, message="Projeto não encontrado.")

    return service_response(status=True, message="Projeto atualizado com sucesso.", data={"project": {**row}})


async def list_sync_runs(conn, query: AdminSyncRunsListQuery) -> dict:
    total = await count_sync_runs(conn)

    offset = get_pagination_offset(query.page, query.page_size)
    rows = await list_sync_runs_paginated(conn, query.page_size, offset)

    return service_response(
        status=True,
        message="Execuções de sincronização carregadas com sucesso.",
        data={
            "sync_runs": rows,
            "pagination": build_pagination(query.page, query.page_size, total),
        },
    )


async def list_sync_run_failures(conn, sync_run_id: int, query: AdminSyncRunErrorsListQuery) -> dict:
    total = await count_sync_run_failures(conn, sync_run_id)

    offset = get_pagination_offset(query.page, query.page_size)
    rows = await list_sync_run_failures_paginated(conn, sync_run_id, query.page_size, offset)

    return service_response(
        status=True,
        message="Falhas da sincronização carregadas com sucesso.",
        data={
            "failures": rows,
            "pagination": build_pagination(query.page, query.page_size, total),
        },
    )
