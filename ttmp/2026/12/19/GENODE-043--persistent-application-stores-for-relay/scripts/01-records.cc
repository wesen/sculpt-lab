#include <database.h>
#include <iostream>

// stdin is exactly the newline-delimited SDK requests from one Fleet worker.
// The caller label is a command argument so pages cannot set it per call.
int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    Database db;
    db.open(argv[1]);
    std::string request;
    while (std::getline(std::cin, request)) {
        try {
            std::cout << db.run(request, argv[2]) << std::endl;
        } catch (int rc) {
            std::cerr << "Database rc=" << rc << " " << sqlite3_errstr(rc) << std::endl;
            std::cout << R"({"error":"Records SQL failure"})" << std::endl;
        }
    }
}
