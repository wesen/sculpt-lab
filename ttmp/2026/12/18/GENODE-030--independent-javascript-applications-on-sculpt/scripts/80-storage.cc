// From the Genode tree, with T pointing at the date directory containing the tickets.
// g++ -std=c++20 -Irepos/gems/experiments/services/include -Ibuild/native-v8/chromium/third_party/sqlite/src/amalgamation "$T"/GENODE-030--*/scripts/80-storage.cc "$T"/GENODE-022--*/sources/local/sqlite3.o -lm -o /tmp/check-storage
// /tmp/check-storage "$(mktemp -d)/notes.db"
#include <database.h>
#include <cassert>
#include <iostream>

int main(int argc,char **argv) {
    assert(argc==2);
    Database db;
    db.open(argv[1]);
    auto seed=[&](char const *route, int value) {
        auto sql=R"({"op":"sdk","name":"_studio","args":"{}","init":true,"sql":"CREATE TABLE x(n); INSERT INTO x VALUES()"
                 +std::to_string(value)+R"();"})";
        assert(db.run(sql,route)==R"({"value":null})");
    };
    seed("manager -> call",10);
    seed("fleet -> tasks",20);
    seed("fleet -> tally -> call",30);
    auto read=R"({"op":"sdk","name":"tally","args":"{}","init":false,"sql":"SELECT n FROM x"})";
    assert(db.run(read,"manager -> call")==R"({"value":10})");
    assert(db.run(read,"fleet -> tasks -> call")==R"({"value":20})");
    assert(db.run(read,"fleet -> tally")==R"({"value":30})");
    assert(db.run(read,"application -> call")==R"({"value":30})");
    assert(db.run(read,"alpha -> call").starts_with(R"({"error":)"));
    assert(db.run(R"({"op":"sdk","args":"{}","init":false,"sql":"SELECT n FROM x"})","fleet -> tasks")==R"({"value":20})");
    for (auto bad:{"", "other -> call", "fleet -> _studio", "fleet -> 1", "fleet -> tasks -> tally", "fleet -> path/name"})
        assert(db.run(read,bad).starts_with(R"({"error":)"));
    auto list=R"({"op":"list"})";
    assert(db.run(list,"fleet -> tally")==R"({"error":"database operation"})");
    assert(db.run(list,"manager -> call")==R"({"error":"database operation"})");
    for (auto route:{"application -> call","alpha -> call","beta -> call"})
        assert(db.run(list,route)==R"({"total":0,"items":[]})");
    std::cout<<"Distinct manager, tasks and tally rows, rejected malformed routes and out-of-scope operations, existing Notebook and Studio calls passed\n";
}
