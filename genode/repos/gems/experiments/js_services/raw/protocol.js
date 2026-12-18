/* Shared by the two consumers of panel requests. The default Genode Report
   buffer is 4096 bytes. Every record also carries its final NUL. */
const protocol = (() => {
  "use strict"
  const escape = encodeURIComponent, decode = unescape
  const maxGeneration = "f".repeat(32) // a 128-bit identifier in hexadecimal
  return Object.freeze({
    fits: text => text.length < 4096 && decode(escape(text)).length < 4096,
    valid: value => value && typeof value.generation === "string" &&
      /^[A-Za-z0-9_-]{1,32}$/.test(value.generation) &&
      Number.isSafeInteger(value.seq) && value.seq > 0,
    maxGeneration
  })
})()
;
