# Twiggy Genie
## Run
    pip install -r requirements.txt
    # unzip the dataset into data/
    export LLM_API_KEY=... LLM_BASE_URL=https://api.groq.com/openai/v1 LLM_MODEL=llama-3.3-70b-versatile
    uvicorn app.server:app --port 8000
    python -m pytest -q
    python evals/run.py

## Test token
    curl -X POST localhost:8000/api/eval/token -H 'content-type: application/json' -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

MCP Inspector: `npx @modelcontextprotocol/inspector`, Streamable HTTP, `http://localhost:8000/mcp`, header `Authorization: Bearer <token>`.

## Eval results
Not run yet.
