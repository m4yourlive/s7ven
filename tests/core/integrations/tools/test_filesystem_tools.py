
import base64
from pathlib import Path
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
    policy = FileSystemAccessPolicy(
        allowed_roots=(tmp_path,),
        allow_read=True,
        allow_write=True,
        allow_delete=True,
    )
    service = FileSystemService(policy)
    service.start()
    return service


def make_call(tool_name: str, arguments: dict) -> ToolCall:
    return ToolCall(
        tool_name=tool_name,
        arguments=arguments,
        call_id=uuid4(),
    )


@pytest.mark.asyncio
async def test_read_text_file(filesystem_service, tmp_path):
    path = tmp_path / "sample.txt"
    path.write_text("Hello Seven", encoding="utf-8")

    result = await ReadTextFileTool(filesystem_service).execute(
        make_call("filesystem.read_text", {"path": str(path)})
    )

    assert result.success is True
    assert result.output["content"] == "Hello Seven"


@pytest.mark.asyncio
async def test_read_binary_file(filesystem_service, tmp_path):
    content = b"\x00\x01\x02\xff"
    path = tmp_path / "sample.bin"
    path.write_bytes(content)

    result = await ReadBinaryFileTool(filesystem_service).execute(
        make_call("filesystem.read_binary", {"path": str(path)})
    )

    assert result.success is True
    assert base64.b64decode(result.output["content_base64"]) == content


@pytest.mark.asyncio
async def test_list_directory(filesystem_service, tmp_path):
    (tmp_path / "sample.txt").write_text("data", encoding="utf-8")

    result = await ListDirectoryTool(filesystem_service).execute(
        make_call("filesystem.list_directory", {"path": str(tmp_path)})
    )

    assert result.success is True
    assert result.metadata["entry_count"] == 1
    assert result.output[0]["name"] == "sample.txt"


@pytest.mark.asyncio
async def test_get_file_metadata(filesystem_service, tmp_path):
    path = tmp_path / "sample.txt"
    path.write_text("data", encoding="utf-8")

    result = await GetFileMetadataTool(filesystem_service).execute(
        make_call("filesystem.get_metadata", {"path": str(path)})
    )

    assert result.success is True
    assert result.output["name"] == "sample.txt"
    assert result.output["is_file"] is True


@pytest.mark.asyncio
async def test_write_text_file(filesystem_service, tmp_path):
    path = tmp_path / "written.txt"

    result = await WriteTextFileTool(filesystem_service).execute(
        make_call(
            "filesystem.write_text",
            {"path": str(path), "content": "Seven"},
        )
    )

    assert result.success is True
    assert path.read_text(encoding="utf-8") == "Seven"
    assert result.metadata["confirmation_required"] is True


@pytest.mark.asyncio
async def test_write_binary_file(filesystem_service, tmp_path):
    path = tmp_path / "written.bin"
    content = b"\x00\x10\xff"

    result = await WriteBinaryFileTool(filesystem_service).execute(
        make_call(
            "filesystem.write_binary",
            {
                "path": str(path),
                "content_base64": base64.b64encode(content).decode("ascii"),
            },
        )
    )

    assert result.success is True
    assert path.read_bytes() == content
    assert result.metadata["confirmation_required"] is True


@pytest.mark.asyncio
async def test_write_binary_rejects_invalid_base64(filesystem_service):
    result = await WriteBinaryFileTool(filesystem_service).execute(
        make_call(
            "filesystem.write_binary",
            {
                "path": "invalid.bin",
                "content_base64": "not-valid-base64!",
            },
        )
    )

    assert result.success is False
    assert "Invalid Base64" in result.error


@pytest.mark.asyncio
async def test_create_directory(filesystem_service, tmp_path):
    path = tmp_path / "new-directory"

    result = await CreateDirectoryTool(filesystem_service).execute(
        make_call("filesystem.create_directory", {"path": str(path)})
    )

    assert result.success is True
    assert path.is_dir()
    assert result.metadata["confirmation_required"] is True


@pytest.mark.asyncio
async def test_delete_file(filesystem_service, tmp_path):
    path = tmp_path / "delete.txt"
    path.write_text("delete", encoding="utf-8")

    result = await DeleteFileTool(filesystem_service).execute(
        make_call("filesystem.delete_file", {"path": str(path)})
    )

    assert result.success is True
    assert not path.exists()
    assert result.metadata["confirmation_required"] is True


@pytest.mark.asyncio
async def test_delete_directory(filesystem_service, tmp_path):
    path = tmp_path / "empty-directory"
    path.mkdir()

    result = await DeleteDirectoryTool(filesystem_service).execute(
        make_call("filesystem.delete_directory", {"path": str(path)})
    )

    assert result.success is True
    assert not path.exists()
    assert result.metadata["confirmation_required"] is True
