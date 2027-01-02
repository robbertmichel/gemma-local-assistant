#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <iostream>

int main() {
    @autoreleasepool {
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        if (!device) return 2;
        unsigned family = 0;
        for (unsigned next = 7; next <= 20; ++next) {
            if (![device supportsFamily:static_cast<MTLGPUFamily>(1000 + next)]) break;
            family = next;
        }
        std::cout << family << '\n';
        return family ? 0 : 3;
    }
}
