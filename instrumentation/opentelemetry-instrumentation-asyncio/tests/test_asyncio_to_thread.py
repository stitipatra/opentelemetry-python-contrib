# Copyright The OpenTelemetry Authors
# SPDX-License-Identifier: Apache-2.0
import asyncio
import functools
import time
from unittest.mock import patch

# pylint: disable=no-name-in-module
from opentelemetry.instrumentation.asyncio import AsyncioInstrumentor
from opentelemetry.instrumentation.asyncio.environment_variables import (
    OTEL_PYTHON_ASYNCIO_TO_THREAD_FUNCTION_NAMES_TO_TRACE,
)
from opentelemetry.test.test_base import TestBase
from opentelemetry.trace import StatusCode, get_tracer


class TestAsyncioToThread(TestBase):
    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_ASYNCIO_TO_THREAD_FUNCTION_NAMES_TO_TRACE: "multiply,failing_function"
        },
    )
    def setUp(self):
        super().setUp()
        AsyncioInstrumentor().instrument()
        self._tracer = get_tracer(
            __name__,
        )

    def tearDown(self):
        super().tearDown()
        AsyncioInstrumentor().uninstrument()

    def test_to_thread(self):
        def multiply(x, y):
            return x * y

        async def to_thread():
            result = await asyncio.to_thread(multiply, 2, 3)
            assert result == 6

        with self._tracer.start_as_current_span("root"):
            asyncio.run(to_thread())
        spans = self.memory_exporter.get_finished_spans()

        self.assertEqual(len(spans), 2)
        assert spans[0].name == "asyncio to_thread-multiply"
        for metric in self.memory_metrics_reader.get_metrics_data().resource_metrics[0].scope_metrics[0].metrics:
            if metric.name == "asyncio.process.duration":
                for point in metric.data.data_points:
                    self.assertEqual(point.attributes["type"], "to_thread")
                    self.assertEqual(point.attributes["name"], "multiply")
            if metric.name == "asyncio.process.created":
                for point in metric.data.data_points:
                    self.assertEqual(point.attributes["type"], "to_thread")
                    self.assertEqual(point.attributes["name"], "multiply")

    def test_to_thread_span_duration(self):
        def multiply(x, y):
            time.sleep(0.1)
            return x * y

        async def to_thread():
            result = await asyncio.to_thread(multiply, 2, 3)
            assert result == 6

        with self._tracer.start_as_current_span("root"):
            asyncio.run(to_thread())

        spans = self.memory_exporter.get_finished_spans()

        self.assertEqual(len(spans), 2)

        to_thread_span = spans[0]

        span_duration_nanos = (
            to_thread_span.end_time - to_thread_span.start_time
        )

        self.assertGreaterEqual(
            span_duration_nanos,
            0.1 * 10**9,
        )

    def test_to_thread_exception(self):
        def failing_function():
            raise ValueError("boom")

        async def to_thread():
            await asyncio.to_thread(failing_function)

        with self._tracer.start_as_current_span("root"):
            with self.assertRaisesRegex(ValueError, "boom"):
                asyncio.run(to_thread())

        spans = self.memory_exporter.get_finished_spans()

        self.assertEqual(len(spans), 2)

        to_thread_span = spans[0]

        self.assertEqual(
            to_thread_span.status.status_code,
            StatusCode.ERROR,
        )

        self.assertEqual(len(to_thread_span.events), 1)
        self.assertEqual(
            to_thread_span.events[0].name,
            "exception",
        )

    def test_to_thread_partial_func(self):
        def multiply(x, y):
            return x * y

        double = functools.partial(multiply, 2)

        async def to_thread():
            result = await asyncio.to_thread(double, 3)
            assert result == 6

        with self._tracer.start_as_current_span("root"):
            asyncio.run(to_thread())
        spans = self.memory_exporter.get_finished_spans()

        self.assertEqual(len(spans), 2)
        assert spans[0].name == "asyncio to_thread-multiply"
        for metric in self.memory_metrics_reader.get_metrics_data().resource_metrics[0].scope_metrics[0].metrics:
            if metric.name == "asyncio.process.duration":
                for point in metric.data.data_points:
                    self.assertEqual(point.attributes["type"], "to_thread")
                    self.assertEqual(point.attributes["name"], "multiply")
            if metric.name == "asyncio.process.created":
                for point in metric.data.data_points:
                    self.assertEqual(point.attributes["type"], "to_thread")
                    self.assertEqual(point.attributes["name"], "multiply")
