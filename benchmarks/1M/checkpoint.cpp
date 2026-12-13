// Synthetic CPU-only check with the pinned Basalt prompt boundary helpers.
// Build with g++ -std=c++17 -I<basalt>/src -I<basalt>/include checkpoint.cpp
#include "program/serve/prompt_parts.hpp"
#include <iostream>
#include <cassert>
using namespace basalt::program::serve;
int main() {
    // Distinct stand-in token IDs for role headers. No inference, model or GPU is involved.
    const int64_t hdr=5, user=9, reply=13, sys=15;
    const int n=1000000, split=n-82;
    std::vector<int64_t> first(n,77);
    first[0]=hdr; first[1]=sys; first[10]=hdr; first[11]=user;
    first[n-5]=hdr; first[n-4]=reply;
    auto second=first;
    second[split]=101;
    const auto t=turn_boundary(first,n,0,hdr,reply,true);
    const auto r=root_boundary(first,t,hdr,reply,2048,sys);
    const auto prefix=std::mismatch(first.begin(),first.end(),second.begin()).first-first.begin();
    assert(r<0 && t>prefix && prefix==split);
    std::cout<<"Single user message: common tokens="<<prefix<<", root="<<r<<", turn="<<t<<". Neither is a reusable checkpoint.\n";
    auto follow=first;
    follow.insert(follow.end(),{111,112,hdr,user,101,hdr,reply});
    assert(std::equal(first.begin(),first.begin()+t,follow.begin()));
    std::cout<<"Preserved conversation: previous turn prefix matches through "<<t<<" tokens.\n";
}
