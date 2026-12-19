  // Compile distinct functions, retain them through the checksum, then
  // request a collection. Test only. The body has no DOM or network access.
  {
    auto* state = ToScriptStateForMainWorld(app->frame.Get());
    ScriptState::Scope scope(state);
    auto* isolate = state->GetIsolate();
    auto context = state->GetContext();
    auto program = v8::String::NewFromUtf8Literal(isolate, R"JS(
      (() => {
        const fs = [];
        const n = 256;
        for (let k=0; k<n; ++k)
          fs.push(Function("x","let s="+k+"; for(let i=0;i<x;i++) s+=i;return s;"));
        for(let round=0; round<n; ++round) {
          for (let k=0; k<n; ++k) {
            if (fs[k](round) !== k + round*(round-1)/2) return false;
          }
        }
        return true;
      })()
    )JS");
    v8::Local<v8::Script> compiled;
    v8::Local<v8::Value> answer;
    if (!v8::Script::Compile(context,program).ToLocal(&compiled) ||
        !compiled->Run(context).ToLocal(&answer) || !answer->IsTrue()) return 0;
    isolate->LowMemoryNotification();
    app->Log("CODE_JS pass");
  }
