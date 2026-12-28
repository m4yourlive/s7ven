
"""S7VEN desktop application entry point."""

import sys

from seven.core.di.container import SevenContainer, shutdown_container
from seven.gui import WebViewApplication
from seven.gui.async_runner import AsyncLoopRunner
from seven.gui.bridge import FrontendBridge
from seven.core.config.bootstrap import initialize_user_environment


def main() -> int:
    """Initialize and run the S7VEN desktop application."""
    initialize_user_environment()

    container = SevenContainer()
    async_runner = AsyncLoopRunner()
    runner_started = False

    try:
        async_runner.start()
        runner_started = True

        runtime_manager = container.runtime_manager()

        if not container.config_manager().is_loaded:
            container.config_manager().load()

        async_runner.run(
            container.database_manager().initialize()
        )

        bridge = FrontendBridge(
            voice_assistant_provider=lambda: container.voice_assistant(),
            voice_config_provider=lambda: container.config_manager().config.voice,
            ai_pipeline_provider=lambda: container.ai_pipeline(),
            database_session_manager_provider=lambda: (
                container.database_session_manager()
            ),
            confirmation_manager_provider=lambda: (
                container.confirmation_manager()
            ),
            async_runner_provider=lambda: async_runner,
            user_data_deletion_service_provider=(
                container.user_data_deletion_service
            ),
            config_manager_provider=lambda: container.config_manager(),
            ai_configuration_coordinator_provider=lambda: (
                container.ai_configuration_coordinator()
            ),
            ollama_model_discovery_provider=lambda **kwargs: (
                container.ollama_model_discovery(**kwargs)
            ),           
        )

        try:
            application = WebViewApplication(
                runtime_manager=runtime_manager,
                bridge=bridge,
            )
        except TypeError as exc:
            if "bridge" not in str(exc):
                raise

            application = WebViewApplication(
                runtime_manager=runtime_manager,
            )
            application.bridge = bridge

        create_tray_controller = getattr(
            application,
            "create_tray_controller",
            None,
        )

        if callable(create_tray_controller):
            create_tray_controller()

        application.run()

        return 0

    finally:
        try:
            if runner_started:
                shutdown_container(
                    container,
                    async_runner=async_runner,
                    stop_runtime=False,
                )
        finally:
            if runner_started:
                async_runner.stop()


if __name__ == "__main__":
    sys.exit(main())
