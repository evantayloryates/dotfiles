# runpod

Taylor's personal Runpod account: rented GPU and CPU machines (pods),
serverless endpoints, templates, volumes, the GPU catalog with prices and
stock, and billing. Operations are Runpod's own tools with `-` written as `_`
(`list-pods` is `runpod:list_pods`).

## Money

The account is prepaid. Anything running spends it until stopped or deleted.

- Before any create (`create_pod`, `create_endpoint`, `create_network_volume`,
  `create_cluster`, `deploy_hub_repo` ...): read the price from the catalog,
  tell Taylor the plan and hourly price, and wait for a yes in the
  conversation. If the price changes, ask again.
- A stopped pod still bills for its disk. Only `delete_pod` ends the cost, and
  it deletes the pod's disk.
- Stop, change or delete only what this conversation created or what Taylor
  named. For anything else, report the id and let Taylor decide.
- When done, list what you created, with ids and hourly prices, and what is
  still running.

## Where to start

- Balance: `get_balance`. Running machines: `list_pods`, `list_endpoints`.
- GPUs with price and stock: `list_gpu_types` (availability only when asked
  for), `get_capacity`.
- Some operations show only their call shape. `describe_tool` with the
  original tool name (`create-pod`) returns every field.
- Official procedures: `list_guides`, then `read_guide` (`runpod-mcp` routes to
  the right one). Facts: `lookup_concept`, `search_docs`.
- One command inside a pod: `exec_pod`, an argv array, at most 25 s. Start long
  work detached with its output sent to a file, and poll the file.
- Lists are paged: follow `pagination.nextCursor` while `hasNextPage` is true.

File transfer, SSH and interactive terminals are not here; use `runpodctl`.
