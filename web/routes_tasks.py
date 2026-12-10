"""Local task list and read-only schedule inventory for the web interface."""

from flask import Blueprint, request

from web.task_store import add_task, delete_task, list_tasks, scheduled_jobs, update_task


task_api = Blueprint("task_api", __name__)


@task_api.get("/api/tasks")
def tasks():
    return {"tasks": list_tasks(), "scheduled": scheduled_jobs()}


@task_api.post("/api/tasks")
def create_task():
    data = request.get_json(silent=True) or {}
    try:
        return add_task(data.get("title", "")), 201
    except (ValueError, AttributeError):
        return {"error": "Give a task title under 200 characters"}, 400


@task_api.patch("/api/tasks/<identifier>")
def change_task(identifier: str):
    data = request.get_json(silent=True) or {}
    try:
        return update_task(identifier, state=data.get("state"))
    except ValueError as exc:
        return {"error": str(exc)}, 400


@task_api.delete("/api/tasks/<identifier>")
def remove_task(identifier: str):
    try:
        delete_task(identifier)
    except ValueError as exc:
        return {"error": str(exc)}, 404
    return {"deleted": True}
