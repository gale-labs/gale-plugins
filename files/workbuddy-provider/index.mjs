// The relay owns authentication. Options are visible in the desktop editor.
function normalizeMessage(message) {
  const copy = { ...message };
  if (copy.role === 'developer') copy.role = 'system';
  if (Array.isArray(copy.content)) {
    copy.content = copy.content.map(part =>
      part?.type === 'image_url' && typeof part.image_url === 'string'
        ? { ...part, image_url: { url: part.image_url } } : part);
  }
  return copy;
}

export function encode(ctx, env) {
  const messages = ctx.body.messages.map(normalizeMessage);
  if (messages[0]?.role !== 'system') {
    messages.unshift({ role: 'system', content: env.options.system_prompt?.trim() || 'You are a helpful assistant.' });
  }
  const model = ctx.upstream_model.replace(/^global:/, '');
  const body = { ...ctx.body, model, messages, stream: true };
  if (env.options.include_usage && body.stream_options?.include_usage == null) {
    body.stream_options = { ...body.stream_options, include_usage: true };
  }
  const [conversation, message, request, conversationId] = env.ids;
  return {
    path: '/v2/chat/completions',
    body,
    headers: {
      'Accept': 'application/json, text/event-stream',
      // The international endpoint tightened its channel check: a chat without
      // all three conversation headers answers 400 / 11-128 "conversation id
      // missing". The id is per conversation, so the host mints one per request
      // here; a client that sends its own is not forwarded through this hook.
      'X-Conversation-ID': conversationId,
      'X-Conversation-Request-ID': conversation,
      'X-Conversation-Message-ID': message,
      'X-Request-ID': request,
    },
  };
}

function parseFrame(data) {
  const frame = JSON.parse(data);
  if (frame.error || (frame.code && Number(frame.code) !== 0)) throw Error('Upstream stream error');
  return frame;
}

export function stream(ctx) {
  if (ctx.eof || ctx.data?.trim() === '[DONE]') {
    if (!ctx.state?.finished) throw Error('Incomplete completion');
    return null;
  }
  if (!ctx.data) return null;
  const frame = parseFrame(ctx.data);
  if (!Array.isArray(frame.choices) && !frame.usage) return null;
  const choices = frame.choices ?? [];
  const finished = ctx.state?.finished || choices.some(choice => choice.finish_reason);
  return { chunk: { ...frame, model: ctx.model, choices }, state: { finished } };
}

function mergeTools(message, fragments) {
  const calls = message.tool_calls ??= [];
  for (const part of fragments) {
    const index = part.index ?? 0;
    if (!Number.isInteger(index) || index < 0 || index >= 128) throw Error('Invalid tool index');
    const call = calls[index] ??= { type: 'function', function: { name: '', arguments: '' } };
    if (part.id) call.id = part.id;
    if (part.type) call.type = part.type;
    call.function.name += part.function?.name ?? '';
    call.function.arguments += part.function?.arguments ?? '';
  }
}

// A buffered caller still gets one Chat Completion, including any usage-only
// event after the final delta. A partial answer must never look successful.
export function decode(ctx) {
  if (ctx.body) return Array.isArray(ctx.body.choices) ? ctx.body : null;
  const result = { object: 'chat.completion', id: ctx.request_id, model: ctx.model };
  const choices = new Map();
  for (const event of ctx.sse.replace(/\r\n?/g, '\n').split(/\n\n+/)) {
    const data = event.split('\n').filter(line => line.startsWith('data:'))
      .map(line => line.slice(5).trimStart()).join('\n');
    if (!data) continue;
    if (data.trim() === '[DONE]') break;
    const frame = parseFrame(data);
    if (frame.id) result.id = frame.id;
    if (frame.created) result.created = frame.created;
    if (frame.usage) result.usage = frame.usage;
    for (const part of frame.choices ?? []) {
      const index = part.index ?? 0;
      if (!choices.has(index)) choices.set(index, { index, message: { role: 'assistant', content: null } });
      const choice = choices.get(index);
      const delta = part.delta ?? part.message ?? {};
      for (const key of ['content', 'reasoning_content', 'refusal']) {
        if (typeof delta[key] === 'string') choice.message[key] = (choice.message[key] ?? '') + delta[key];
      }
      if (delta.tool_calls) mergeTools(choice.message, delta.tool_calls);
      if (part.finish_reason) choice.finish_reason = part.finish_reason;
    }
  }
  result.choices = [...choices.values()].sort((a, b) => a.index - b.index);
  if (!choices.size || result.choices.some(c => !c.finish_reason)) return null;
  return result;
}
