#ifndef BASE_GENODE_HANDLE_H_
#define BASE_GENODE_HANDLE_H_

#include "base/scoped_generic.h"

namespace base {

// Owned local reference to a Genode capability or a channel endpoint.
// Only the actual capability is delegated between protection domains.
struct GenodeHandle;

struct GenodeHandleTraits {
  static GenodeHandle* InvalidValue() { return nullptr; }
  static void Free(GenodeHandle*);
};

using ScopedGenodeHandle = ScopedGeneric<GenodeHandle*, GenodeHandleTraits>;

ScopedGenodeHandle CloneGenodeHandle(GenodeHandle* handle);

}  // namespace base

#endif  // BASE_GENODE_HANDLE_H_
