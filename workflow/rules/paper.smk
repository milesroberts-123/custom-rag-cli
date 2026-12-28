rule summarize_paper:
    input:
        paper="results/metadata/paper/{prjna}.json",
    output:
        "results/summary/{prjna}.json",
    benchmark:
        benchmark("summarize_paper", "{prjna}")
    conda:
        "../envs/llm.yaml"
    resources:
        cloud_slots=1,
    params:
        model=config["models"]["summary"],
        model_params=config["models"]["summary_params"],
        provider=config["models"].get("summary_provider", "local"),
        cloud_model=config["models"].get("summary_cloud", "deepseek-v4.1-flash"),
        max_chars=config["paper"]["max_chars"],
        server_url=config["ollama"]["server_url"],
        api_key=config["ollama"]["api_key"],
        cloud_server=config["ollama"]
        .get("cloud", {})
        .get("server_url", "https://ollama.com"),
        cloud_api_key=config["ollama"].get("cloud", {}).get("api_key", ""),
    script:
        "../scripts/summarize_paper.py"
