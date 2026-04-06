# Meltdown Module API

This module is meant to be copied into `unified_platform/program/meltdown/` and loaded by the unified platform without changing the framework code.

## Required HTTP interfaces

- `POST /attack/start`
- `POST /attack/stop`
- `POST /attack/reset`
- `GET /attack/status`

`GET /status` is also kept as a compatibility alias, but the framework should use `GET /attack/status`.

## Start request

The server accepts either:

- `{"demo": "test", "args": []}`
- `{"config": {"demo": "test", "args": []}}`

If no `demo` is provided, the default is `test`.

## Status response

`GET /attack/status` returns the current state and the latest execution summaries, including:

- `status`
- `current_demo`
- `started_at`
- `finished_at`
- `current_config`
- `last_execution`
- `last_report`

## WebSocket event stream

- `WS /attack`

The event stream is used only for runtime events. Control remains on HTTP.

## Event order

The final reporting stage must be emitted in this order:

1. `report_file`
2. `attack_complete`

## Supported demo binaries

- `test`
- `kaslr`
- `reliability`
- `secret`
- `physical_reader`
- `memory_filler`
- `memdump`
