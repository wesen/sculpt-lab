// Privileged operator API. This module has no CLI and never prints its result.
// Only the provisioning process imports it. Runtime inference uses the vault.
import { installed, routes } from './providers.mjs'

export async function credentials(piPath) {
  try {
    const { modelRuntime } = await installed(piPath)
    const grants = {}
    for (const { provider, id } of routes) {
      if (Object.hasOwn(grants, provider)) continue
      const model = modelRuntime.getModel(provider, id)
      if (!model) continue
      const key = (await modelRuntime.getAuth(model))?.auth?.apiKey
      if (typeof key === 'string' && key.trim()) grants[provider] = key
    }
    await modelRuntime.settleCredentialWrites()
    return grants
  } catch {
    // Do not relay SDK diagnostics, request metadata or credentials into logs.
    throw new Error('Could not provision the configured Pi providers')
  }
}
