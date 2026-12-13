// The vendor's public Coding Plan interface is OpenAI-compatible.
// The host owns HTTPS, API-key auth, and the configured base URL.
export function encode(ctx) {
  return {path: '/chat/completions', body: ctx.body};
}

export function decode(ctx) {
  return ctx.body;
}

export function stream(ctx) {
  if (ctx.eof || ctx.data.trim() === '[DONE]') return null;
  return {chunk: JSON.parse(ctx.data)};
}

export function models(provider) {
  return provider.model_ids;
}
