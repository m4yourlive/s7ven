
"""Workflow engine with integration lifecycle event publishing."""

import asyncio

from seven.core.integrations.event_publisher import IntegrationEventPublisher
from seven.core.integrations.events import (
    IntegrationEventStatus,
    IntegrationType,
)
from seven.core.integrations.workflows.engine import WorkflowEngine
from seven.core.integrations.workflows.models import (
    Workflow,
    WorkflowExecution,
    WorkflowStatus,
)


class EventPublishingWorkflowEngine(WorkflowEngine):
    """Publish lifecycle events around workflow execution."""

    def __init__(
        self,
        action_handler,
        validator,
        event_publisher: IntegrationEventPublisher,
        execution_store=None,
        policy=None,
    ) -> None:
        super().__init__(
            action_handler=action_handler,
            validator=validator,
            execution_store=execution_store,
            policy=policy,
        )

        if not isinstance(event_publisher, IntegrationEventPublisher):
            raise TypeError(
                "event_publisher must be an IntegrationEventPublisher."
            )

        self._event_publisher = event_publisher

    async def execute(
        self,
        workflow: Workflow,
        cancellation_event: asyncio.Event | None = None,
    ) -> WorkflowExecution:
        self._event_publisher.publish(
            integration_id=workflow.workflow_id,
            integration_type=IntegrationType.WORKFLOW,
            status=IntegrationEventStatus.STARTED,
            details={
                "workflow_name": workflow.name,
                "step_count": len(workflow.steps),
            },
        )

        try:
            result = await super().execute(
                workflow,
                cancellation_event=cancellation_event,
            )
        except asyncio.CancelledError:
            self._event_publisher.publish(
                integration_id=workflow.workflow_id,
                integration_type=IntegrationType.WORKFLOW,
                status=IntegrationEventStatus.CANCELLED,
                details={"workflow_name": workflow.name},
            )
            raise

        if result.status == WorkflowStatus.COMPLETED:
            status = IntegrationEventStatus.COMPLETED
        elif result.status == WorkflowStatus.CANCELLED:
            status = IntegrationEventStatus.CANCELLED
        else:
            status = IntegrationEventStatus.FAILED

        self._event_publisher.publish(
            integration_id=workflow.workflow_id,
            integration_type=IntegrationType.WORKFLOW,
            status=status,
            details={
                "workflow_name": workflow.name,
                "execution_id": str(result.execution_id),
                "error": result.error,
            },
        )

        return result
    