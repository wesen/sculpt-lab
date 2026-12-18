// This runs as ordinary page JavaScript. It receives no Genode API.
document.querySelector("#binding").value = typeof globalThis.genode
const word = document.querySelector("#word")
const result = document.querySelector("#length")
function countCharacters() {
  const count = Array.from(word.value).length
  result.value = count + (count === 1 ? " character" : " characters")
}
word.addEventListener("input", countCharacters)
countCharacters()
