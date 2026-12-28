
"""Regression tests for asynchronous filesystem tool execution."""

import asyncio
import base64
from pathlib import Path
from threading import get_ident
from uuid import uuid4

import pytest

from seven.core.agents.tools.models import ToolCall
from seven.core.integrations.filesystem.policy import FileSystemAccessPolicy
from seven.core.integrations.filesystem.service import FileSystemService
from seven.core.integrations.tools import (
    CreateDirectoryTool,
    DeleteDirectoryTool,
    DeleteFileTool,
    GetFileMetadataTool,
    ListDirectoryTool,
    ReadBinaryFileTool,
    ReadTextFileTool,
    WriteBinaryFileTool,
    WriteTextFileTool,
)


@pytest.fixture
def filesystem_service(tmp_path: Path) -> FileSystemService:
    service = FileSystemService(
        FileSystemAccessPolicy(
            allowed_roots=(tmp_path,),
            allow_read=True,
            allow_write=True,
            allow_delete=True,
        )
    )
    service.start()
    return service


def make_call(tool_name: str, arguments: dict) -> ToolCall:
    return ToolCall(
        tool_name=tool_name,
        arguments=arguments,
        call_id=uuid4(),
    )


@pytest.mark.asyncio
async def test_all_filesystem_tools_execute_service_operations_in_worker_threads(
    filesystem_service: FileSystemService,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_text = tmp_path / "source.txt"
    source_text.write_text("Seven", encoding="utf-8")

    source_binary = tmp_path / "source.bin"
    source_binary.write_bytes(b"\x00\x01\xff")

    delete_file = tmp_path / "delete.txt"
    delete_file.write_text("Delete", encoding="utf-8")

    delete_directory = tmp_path / "delete-directory"
    delete_directory.mkdir()

    loop_thread_id = get_ident()
    worker_thread_ids: dict[str, int] = {}

    service_methods = (
        "read_text",
        "read_binary",
        "list_directory",
        "get_metadata",
        "write_text",
        "write_binary",
        "create_directory",
        "delete",
        "delete_directory",
    )

    for method_name in service_methods:
        original = getattr(filesystem_service, method_name)

        def tracked(
            *args,
            _name=method_name,
            _original=original,
            **kwargs,
        ):
            worker_thread_ids[_name] = get_ident()
            return _original(*args, **kwargs)

        monkeypatch.setattr(filesystem_service, method_name, tracked)

    tools_and_calls = (
        (
            ReadTextFileTool(filesystem_service),
            make_call(
                "filesystem.read_text",
                {"path": str(source_text)},
            ),
        ),
        (
            ReadBinaryFileTool(filesystem_service),
            make_call(
                "filesystem.read_binary",
                {"path": str(source_binary)},
            ),
        ),
        (
            ListDirectoryTool(filesystem_service),
            make_call(
                "filesystem.list_directory",
                {"path": str(tmp_path)},
            ),
        ),
        (
            GetFileMetadataTool(filesystem_service),
            make_call(
                "filesystem.get_metadata",
                {"path": str(source_text)},
            ),
        ),
        (
            WriteTextFileTool(filesystem_service),
            make_call(
                "filesystem.write_text",
                {
                    "path": str(tmp_path / "written.txt"),
                    "content": "Seven",
                },
            ),
        ),
        (
            WriteBinaryFileTool(filesystem_service),
            make_call(
                "filesystem.write_binary",
                {
                    "path": str(tmp_path / "written.bin"),
                    "content_base64": base64.b64encode(
                        b"\x00\x10\xff"
                    ).decode("ascii"),
                },
            ),
        ),
        (
            CreateDirectoryTool(filesystem_service),
            make_call(
                "filesystem.create_directory",
                {"path": str(tmp_path / "created-directory")},
            ),
        ),
        (
            DeleteFileTool(filesystem_service),
            make_call(
                "filesystem.delete_file",
                {"path": str(delete_file)},
            ),
        ),
        (
            DeleteDirectoryTool(filesystem_service),
            make_call(
                "filesystem.delete_directory",
                {"path": str(delete_directory)},
            ),
        ),
    )

    for tool, call in tools_and_calls:
        result = await tool.execute(call)
        assert result.success is True

    assert set(worker_thread_ids) == set(service_methods)
    assert len(worker_thread_ids) == len(service_methods)
    assert all(
        thread_id != loop_thread_id
        for thread_id in worker_thread_ids.values()
    )
