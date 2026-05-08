# deeptap-sdk-python

Official Python client for the [DeepTap](https://deeptap.ai) research API
(search / research / extract / map / facts / DMCA / A2A).

## Install

```bash
pip install git+https://github.com/RelayOne/deeptap-sdk-python.git
```

Pin to a tag (recommended):

```bash
pip install git+https://github.com/RelayOne/deeptap-sdk-python.git@v0.1.0
```

## Quickstart

```python
from deeptap import Client, SearchRequest

with Client(api_key="dt_live_...") as client:
    res = client.search(SearchRequest(query="vector databases", depth=1))
    for hit in res.results:
        print(hit.url, hit.title)
```

An asyncio mirror is available as `deeptap.AsyncClient` -- the public
method names are identical.

## Endpoints covered

| Method                              | Endpoint                          | Notes                            |
| ----------------------------------- | --------------------------------- | -------------------------------- |
| `client.search(request)`            | `POST /v1/search`                 | depth 1 + depth 2                |
| `client.research(request)`          | `POST /v1/research`               | depth 3, SSE stream + final env  |
| `client.stream_research(request)`   | `POST /v1/research`               | yields each SSE event            |
| `client.extract(request)`           | `POST /v1/extract`                | per-URL extraction               |
| `client.map(request)`               | `POST /v1/map`                    | site link graph                  |
| `client.facts(request)`             | `POST /v1/facts/query`            | structured fact lookup           |
| `client.facts_bulk(request)`        | `POST /v1/facts/bulk-query`       | rapid bulk fact lookup           |
| `client.report_dmca(report)`        | `POST /v1/dmca/report`            | DMCA takedown intake             |
| `client.submit_dmca_counter_notice` | `POST /v1/dmca/counter-notice`    | counter-notice submission        |
| `client.agent_card()`               | `GET /.well-known/agent-card.json`| A2A agent card                   |
| `client.a2a_jsonrpc(req)`           | `POST /a2a/jsonrpc`               | A2A JSON-RPC 2.0                 |

## Authentication modes

```python
from deeptap import BearerAuth, DPoPAuth, MTLSAuth

# Default: Bearer (API key)
Client(api_key="dt_live_...")

# Explicit Bearer
Client(auth=BearerAuth(api_key="dt_live_..."))

# DPoP-bound session token
Client(auth=DPoPAuth(token="opaque-token", proof_header="ey.proof"))

# Mutual TLS (cert is a PEM path or (cert, key) tuple)
Client(auth=MTLSAuth(cert=("client.pem", "client.key"), verify="ca-bundle.pem"))
```

## Errors

Every non-2xx response raises a typed subclass of `deeptap.DeepTapError`:

| HTTP            | Exception                |
| --------------- | ------------------------ |
| 400             | `BadRequestError`        |
| 401             | `AuthenticationError`    |
| 402             | `PaymentRequiredError`   |
| 404             | `NotFoundError`          |
| 429             | `RateLimitedError` (carries `retry_after`) |
| 502 / 503 / 504 | `UpstreamError`          |
| other 5xx       | `ServerError`            |

## Async usage

```python
import asyncio
from deeptap import AsyncClient, SearchRequest

async def main() -> None:
    async with AsyncClient(api_key="dt_live_...") as client:
        res = await client.search(SearchRequest(query="ai"))
        print(len(res.results))

asyncio.run(main())
```

## Streaming research (SSE)

```python
from deeptap import Client, ResearchRequest

with Client(api_key="dt_live_...") as client:
    for event in client.stream_research(ResearchRequest(query="climate adaptation")):
        if event.event == "round":
            print("round", event.data)
        elif event.event == "final":
            print("done", event.data["request_id"])
```

## Documentation

Full reference docs: <https://docs.deeptap.ai>

## Source of truth

This repository is the public release surface for the Python SDK.
The canonical source lives in the [DeepTap monorepo](https://github.com/RelayOne/deeptap)
under `sdk/python/`. Any change must land upstream first; this mirror
updates in lockstep with each tagged SDK release.

## License

MIT. See [LICENSE](LICENSE).
