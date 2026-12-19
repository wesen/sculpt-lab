// Host only. Resolve the same locally registered Pi providers as Slop.
// Only public picker fields cross into the page.
import { realpath } from 'node:fs/promises'
import { dirname, join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { randomUUID } from 'node:crypto'

export const routes = [
  { tier: 'quick', provider: 'lunaroute', id: 'glm-5.3-flash', effort: 'low' },
  { tier: 'default', provider: 'lunaroute', id: 'deepseek-4.1-flash', effort: 'medium' },
  { tier: 'complex', provider: 'bling', id: 'q4', effort: 'low' },
]

// Pi 1.8 installs bin/pi -> dist/bundle/cli.js. Use its SDK and matching
// pi-ai, including provider extensions, without opening a coding session.
export async function installed(piPath = join(dirname(process.execPath), 'pi')) {
  const root = resolve(dirname(await realpath(piPath)), '../..')
  const sdk = await import(pathToFileURL(join(root, 'dist/index.js')))
  const ai = await import(pathToFileURL(join(root, 'node_modules/@earendil-works/pi-ai/dist/index.js')))
  const { modelRuntime } = await sdk.createAgentSessionServices({
    cwd: root,
    resourceLoaderOptions: {
      disabledBuiltinExtensions: ['mcp'], noSkills: true, noContextFiles: true,
      noPromptTemplates: true, noThemes: true,
    },
  })
  return { modelRuntime, ai }
}

// Called only after a private authorization from the guest vault. Never ask
// Pi to resolve credentials here. Bind the approved key to a concrete
// provider and a configured model, bypassing automatic auth and routing.
export async function liveModels(piPath, allow, keys) {
  const { modelRuntime: runtime, ai } = await installed(piPath)
  const session = randomUUID()
  const models = []
  for (const { provider, id, tier, effort } of routes) {
    const apiKey = keys?.[provider]
    if (!allow.includes(provider) || typeof apiKey !== 'string' || !apiKey.trim()) continue
    const model = runtime.getModel(provider, id)
    const backend = runtime.getProvider(provider)
    if (!model || model.provider !== provider || model.id !== id || !backend) continue
    const headers = provider === 'lunaroute' ? {
      'lunaroute-agent': 'slop', 'x-lunaroute-session': session, 'lunaroute-session-id': session,
    } : undefined
    models.push({
      info: {
        provider, id, tier, name: model.name, images: model.input.includes('image'),
        reasoning: model.reasoning, thinkingLevels: ai.getSupportedThinkingLevels(model),
      },
      effort,
      stream(context, { signal, reasoning, maxTokens }) {
        return backend.streamSimple(model, ai.normalizeContext(context), {
          apiKey, headers, signal, reasoning: reasoning === 'off' ? undefined : reasoning,
          maxTokens: Math.min(maxTokens, model.maxTokens),
        })
      },
    })
  }
  return models
}
