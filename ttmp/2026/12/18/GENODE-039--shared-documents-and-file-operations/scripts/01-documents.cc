// Compile and run with check-native.sh from the Genode tree.
#include <database.h>
#include <cassert>
#include <iostream>
#include <fstream>

int main(int argc,char **argv) {
    assert(argc==2);
    std::string base=argv[1], path=base+"/Documents/";
    Database db;
    db.open((base+"/notes.db").c_str());
    auto files=[&](std::string const &r){ return db.run(r,"fleet -> files -> call"); };
    auto notebook=[&](std::string const &r){ return db.run(r,"fleet -> notebook -> call"); };
    auto error=[](std::string const &v){ assert(v.starts_with(R"({"error":)")); };
    auto list=R"({"op":"listdir","path":"/data/Documents"})";
    auto read=R"({"op":"readfile","name":"My 01.md"})";
    auto create=R"({"op":"writefile","name":"My 01.md","body":"","expected":null})";
    assert(files(list)==R"({"value":[]})");
    error(files(read));
    for (auto caller:{"fleet -> tasks","manager -> call","application -> call","fleet -> notebook -> fake"})
        for (auto r:{read,create}) error(db.run(r,caller));
    error(notebook(list));
    error(files(R"({"op":"listdir","path":"/data/Documents/.."})"));
    for (std::string name:{"../notes.txt","/tmp/a.md",".pending","notes.db","a/b.md","x.md\\u0000.txt","é.md"})
        error(files("{\"op\":\"writefile\",\"name\":\""+name+"\",\"body\":\"\",\"expected\":null}"));
    assert(files(create)==R"({"value":0})");
    error(files(create));
    assert(notebook(read)==R"({"value":""})");
    auto edit=R"({"op":"writefile","name":"My 01.md","body":"é\r\n✦\n","expected":""})";
    assert(notebook(edit)==R"({"value":8})");
    assert(files(edit)==R"({"error":"document changed"})");
    assert(files(read)==R"({"value":"é\r\n✦\n"})");
    assert(files(list)==R"({"value":[{"name":"My 01.md","directory":false,"size":8}]})");
    std::ofstream(path+".pending")<<"incomplete";
    assert(files(R"({"op":"writefile","name":"My 01.md","body":"\\u0000","expected":"é\r\n✦\n"})")==R"({"value":6})");
    assert(notebook(read)==R"({"value":"\\u0000"})");
    auto write=[&](std::string const &body) {
        return files(R"({"op":"writefile","name":"a.txt","expected":null,"body":")"+body+"\"}");
    };
    error(write("bad\\u0000nul"));
    error(write("bad\\ud800"));
    error(write(std::string(2047,'x')+"é"));
    assert(write(std::string(2044,'x')+"🌙")==R"({"value":2048})");
    assert(::symlink("a.txt",(path+"link.txt").c_str())==0);
    error(files(R"({"op":"readfile","name":"link.txt"})"));
    error(files(R"({"op":"writefile","name":"link.txt","body":"other","expected":null})"));
    std::ofstream(path+"invalid.txt")<<"\xc0\x80";
    error(notebook(R"({"op":"readfile","name":"invalid.txt"})"));
    assert(::rename(path.c_str(),(base+"/other").c_str())==0);
    assert(::symlink("other",(base+"/Documents").c_str())==0);
    error(files(list));
    error(notebook(read));
    std::cout<<"Records passed route, path, links, empty, conflict, staging, UTF-8, byte and NUL checks\n";
}
