
"""Filesystem tools for autonomous agent integration."""

import asyncio
import base64

from seven.core.agents.tools.interfaces.tool import Tool
from seven.core.agents.tools.models import (
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from seven.core.integrations.filesystem.service import FileSystemService


class FileSystemTool(Tool):
    """Provide shared behavior for filesystem agent tools."""

    def __init__(
        self,
        service: FileSystemService,
        definition: ToolDefinition,
    ) -> None:
        if not isinstance(service, FileSystemService):
            raise TypeError("service must be a FileSystemService instance.")

        self._service = service
        self._definition = definition

    @property
    def definition(self) -> ToolDefinition:
        return self._definition

    def _validate_call(self, call: ToolCall) -> None:
        if not isinstance(call, ToolCall):
            raise TypeError("call must be a ToolCall instance.")

        if call.tool_name != self.definition.name:
            raise ValueError("Tool call name does not match this tool.")


class ReadTextFileTool(FileSystemTool):
    """Read authorized text files."""

    def __init__(self, service: FileSystemService) -> None:
        super().__init__(service, ToolDefinition(
            name="filesystem.read_text",
            description="Read the contents of an authorized text file.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "encoding": {"type": "string"},
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        ))

    async def execute(self, call: ToolCall) -> ToolResult:
        self._validate_call(call)
        result = await asyncio.to_thread(
            self._service.read_text,
            call.arguments["path"],
            encoding=call.arguments.get("encoding", "utf-8"),
        )
        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output={
                "path": str(result.path),
                "content": result.content,
                "encoding": result.encoding,
                "size_bytes": result.size_bytes,
            },
            metadata={"operation": "read_text", "filesystem": True},
        )


class ReadBinaryFileTool(FileSystemTool):
    """Read authorized binary files."""

    def __init__(self, service: FileSystemService) -> None:
        super().__init__(service, ToolDefinition(
            name="filesystem.read_binary",
            description="Read an authorized binary file as Base64.",
            parameters={
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
                "additionalProperties": False,
            },
        ))

    async def execute(self, call: ToolCall) -> ToolResult:
        self._validate_call(call)
        result = await asyncio.to_thread(
            self._service.read_binary,
            call.arguments["path"],
        )
        content_base64 = await asyncio.to_thread(
            base64.b64encode,
            result.content,
        )
        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output={
                "path": str(result.path),
                "content_base64": content_base64.decode("ascii"),
                "encoding": "base64",
                "size_bytes": result.size_bytes,
            },
            metadata={"operation": "read_binary", "filesystem": True},
        )


class ListDirectoryTool(FileSystemTool):
    """List entries in an authorized directory."""

    def __init__(self, service: FileSystemService) -> None:
        super().__init__(service, ToolDefinition(
            name="filesystem.list_directory",
            description="List entries in an authorized directory.",
            parameters={
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
                "additionalProperties": False,
            },
        ))

    async def execute(self, call: ToolCall) -> ToolResult:
        self._validate_call(call)
        entries = await asyncio.to_thread(
            self._service.list_directory,
            call.arguments["path"],
        )
        output = [
            {
                "path": str(entry.path),
                "name": entry.name,
                "is_file": entry.is_file,
                "is_directory": entry.is_directory,
                "is_symlink": entry.is_symlink,
                "size_bytes": entry.size_bytes,
            }
            for entry in entries
        ]
        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output=output,
            metadata={
                "operation": "list_directory",
                "filesystem": True,
                "entry_count": len(output),
            },
        )


class GetFileMetadataTool(FileSystemTool):
    """Inspect metadata of an authorized filesystem entry."""

    def __init__(self, service: FileSystemService) -> None:
        super().__init__(service, ToolDefinition(
            name="filesystem.get_metadata",
            description="Get metadata for an authorized file or directory.",
            parameters={
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
                "additionalProperties": False,
            },
        ))

    async def execute(self, call: ToolCall) -> ToolResult:
        self._validate_call(call)
        result = await asyncio.to_thread(
            self._service.get_metadata,
            call.arguments["path"],
        )
        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output={
                "path": str(result.path),
                "name": result.name,
                "extension": result.extension,
                "size_bytes": result.size_bytes,
                "is_file": result.is_file,
                "is_directory": result.is_directory,
                "is_symlink": result.is_symlink,
                "created_at": result.created_at,
                "modified_at": result.modified_at,
            },
            metadata={"operation": "get_metadata", "filesystem": True},
        )


class WriteTextFileTool(FileSystemTool):
    """Write text content to an authorized file."""

    def __init__(self, service: FileSystemService) -> None:
        super().__init__(service, ToolDefinition(
            name="filesystem.write_text",
            description="Write text to an authorized file.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                    "encoding": {"type": "string"},
                    "overwrite": {"type": "boolean"},
                    "create_parents": {"type": "boolean"},
                },
                "required": ["path", "content"],
                "additionalProperties": False,
            },
            requires_confirmation=True,
        ))

    async def execute(self, call: ToolCall) -> ToolResult:
        self._validate_call(call)
        result = await asyncio.to_thread(
            self._service.write_text,
            path=call.arguments["path"],
            content=call.arguments["content"],
            encoding=call.arguments.get("encoding", "utf-8"),
            overwrite=call.arguments.get("overwrite", False),
            create_parents=call.arguments.get("create_parents", False),
        )
        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output={
                "path": str(result.path),
                "bytes_written": result.bytes_written,
                "created": result.created,
            },
            metadata={
                "operation": "write_text",
                "filesystem": True,
                "confirmation_required": True,
            },
        )


class WriteBinaryFileTool(FileSystemTool):
    """Write Base64-encoded binary content to an authorized file."""

    def __init__(self, service: FileSystemService) -> None:
        super().__init__(service, ToolDefinition(
            name="filesystem.write_binary",
            description=(
                "Write Base64-encoded binary content to an authorized file."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content_base64": {"type": "string"},
                    "overwrite": {"type": "boolean"},
                    "create_parents": {"type": "boolean"},
                },
                "required": ["path", "content_base64"],
                "additionalProperties": False,
            },
            requires_confirmation=True,
        ))

    async def execute(self, call: ToolCall) -> ToolResult:
        self._validate_call(call)

        try:
            content = await asyncio.to_thread(
                base64.b64decode,
                call.arguments["content_base64"],
                validate=True,
            )
        except (ValueError, TypeError) as error:
            return ToolResult(
                call_id=call.call_id,
                tool_name=self.definition.name,
                success=False,
                error=f"Invalid Base64 content: {error}",
            )

        result = await asyncio.to_thread(
            self._service.write_binary,
            path=call.arguments["path"],
            content=content,
            overwrite=call.arguments.get("overwrite", False),
            create_parents=call.arguments.get("create_parents", False),
        )
        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output={
                "path": str(result.path),
                "bytes_written": result.bytes_written,
                "created": result.created,
            },
            metadata={
                "operation": "write_binary",
                "filesystem": True,
                "confirmation_required": True,
            },
        )


class CreateDirectoryTool(FileSystemTool):
    """Create a directory inside an authorized filesystem root."""

    def __init__(self, service: FileSystemService) -> None:
        super().__init__(
            service,
            ToolDefinition(
                name="filesystem.create_directory",
                description=(
                    "Create a directory in an authorized filesystem location. "
                    "Requires user confirmation."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "parents": {"type": "boolean"},
                        "exist_ok": {"type": "boolean"},
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
                requires_confirmation=True,
                timeout_seconds=30.0,
            ),
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        self._validate_call(call)

        path = await asyncio.to_thread(
            self._service.create_directory,
            path=call.arguments["path"],
            parents=call.arguments.get("parents", False),
            exist_ok=call.arguments.get("exist_ok", False),
        )

        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output={"path": str(path)},
            metadata={
                "operation": "create_directory",
                "filesystem": True,
                "confirmation_required": True,
            },
        )


class DeleteFileTool(FileSystemTool):
    """Delete a file inside an authorized filesystem root."""

    def __init__(self, service: FileSystemService) -> None:
        super().__init__(
            service,
            ToolDefinition(
                name="filesystem.delete_file",
                description=(
                    "Delete a file in an authorized filesystem location. "
                    "Requires user confirmation."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
                requires_confirmation=True,
                timeout_seconds=30.0,
            ),
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        self._validate_call(call)

        deleted_path = await asyncio.to_thread(
            self._service.delete,
            call.arguments["path"],
        )

        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output={"path": str(deleted_path), "deleted": True},
            metadata={
                "operation": "delete_file",
                "filesystem": True,
                "confirmation_required": True,
            },
        )


class DeleteDirectoryTool(FileSystemTool):
    """Delete an empty directory inside an authorized filesystem root."""

    def __init__(self, service: FileSystemService) -> None:
        super().__init__(
            service,
            ToolDefinition(
                name="filesystem.delete_directory",
                description=(
                    "Delete an empty directory in an authorized filesystem "
                    "location. Requires user confirmation."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
                requires_confirmation=True,
                timeout_seconds=30.0,
            ),
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        self._validate_call(call)

        deleted_path = await asyncio.to_thread(
            self._service.delete_directory,
            call.arguments["path"],
        )

        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output={
                "path": str(deleted_path),
                "deleted": True,
            },
            metadata={
                "operation": "delete_directory",
                "filesystem": True,
                "confirmation_required": True,
            },
        )
