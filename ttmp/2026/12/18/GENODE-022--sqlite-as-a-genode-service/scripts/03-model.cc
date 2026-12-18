#include <database.h>
#include <iostream>
int main(int argc,char **argv) {
    Database db;
    try {
        db.open(argc>1?argv[1]:":memory:");
        std::string line;
        while(std::getline(std::cin,line)) std::cout<<db.run(line)<<std::endl;
    } catch (int rc) { std::cerr<<rc<<" "<<db.error()<<std::endl; return 1; }
}
