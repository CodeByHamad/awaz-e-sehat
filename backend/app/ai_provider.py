import json
import logging
import os

log = logging.getLogger(__name__)


def provider_failure(operation, error):
    status = (getattr(error, "status_code", None) or getattr(error, "code", None)
              or getattr(getattr(error, "response", None), "status_code", None))
    log.warning("provider_failure operation=%s error_type=%s", operation, type(error).__name__)
    if status in {401, 403}:
        return "Provider rejected the credentials or access was denied."
    if status == 429:
        return "Provider rate limit or quota reached."
    if status == 404:
        return "Configured model or endpoint is unavailable."
    return "Provider unavailable or returned an invalid response."


def provider_settings():
    provider = os.getenv("AI_PROVIDER", "").strip().lower()
    if provider == "gemini":
        return provider, os.getenv("GEMINI_API_KEY"), os.getenv("GEMINI_MODEL"), None
    if provider == "openai":
        return provider, os.getenv("OPENAI_API_KEY"), os.getenv("OPENAI_MODEL"), os.getenv("OPENAI_BASE_URL")
    return "compatible", os.getenv("LLM_API_KEY"), os.getenv("LLM_MODEL"), os.getenv("LLM_BASE_URL")


def configured():
    provider, key, model, base = provider_settings()
    return bool(key and model and (provider != "compatible" or base))


def grounded_urls(query):
    from google import genai
    from google.genai import types

    with genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(timeout=9000)) as client:
        response = client.interactions.create(
            model=os.environ["GEMINI_MODEL"], input=query, tools=[{"type": "google_search"}])
    return [
        citation.url
        for step in response.steps or []
        if step.type == "model_output"
        for block in step.content or []
        if block.type == "text"
        for citation in block.annotations or []
        if citation.type == "url_citation" and citation.url
    ]


def structured(prompt, payload, schema):
    if not configured():
        return None
    provider, key, model, base = provider_settings()
    content = json.dumps(payload, ensure_ascii=False)
    if provider == "gemini":
        from google import genai
        from google.genai import types

        with genai.Client(api_key=key, http_options=types.HttpOptions(timeout=9000)) as client:
            response = client.models.generate_content(
                model=model, contents=content,
                config=types.GenerateContentConfig(system_instruction=prompt, response_mime_type="application/json",
                                                   response_schema=schema))
        return schema.model_validate_json(response.text or "{}")
    from openai import OpenAI

    with OpenAI(api_key=key, base_url=base, timeout=9, max_retries=0) as client:
        response = client.chat.completions.create(
            model=model, response_format={"type": "json_object"}, messages=[
                {"role": "system", "content": prompt + "\nJSON schema: " + json.dumps(schema.model_json_schema())},
                {"role": "user", "content": content},
            ])
    return schema.model_validate_json(response.choices[0].message.content or "{}")
