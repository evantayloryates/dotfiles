#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#include <dlfcn.h>
#include <unistd.h>

// Private DisplayServices API: the same level as the brightness keys and slider.
static bool (*canChange)(CGDirectDisplayID);
static int (*getBrightness)(CGDirectDisplayID, float *);
static int (*setBrightness)(CGDirectDisplayID, float);

static int percent(CGDirectDisplayID display) {
    float brightness = -1;
    if (getBrightness(display, &brightness) || !(brightness >= 0 && brightness <= 1)) return -1;
    return brightness == 0 ? 0 : MAX(1, (int)lroundf(100 * brightness));
}

// The built-in display, or with the lid closed an external one macOS can dim.
static CGDirectDisplayID findDisplay(void) {
    CGDirectDisplayID displays[16], found = kCGNullDirectDisplay;
    uint32_t count = 0;
    if (CGGetActiveDisplayList(16, displays, &count)) return found;
    for (uint32_t i = 0; i < count; i++) {
        if (!canChange(displays[i])) continue;
        if (CGDisplayIsBuiltin(displays[i])) return displays[i];
        if (found == kCGNullDirectDisplay) found = displays[i];
    }
    return found;
}

static BOOL run(CGDirectDisplayID display, NSString *action, int on) {
    int before = percent(display);
    if (before < 0) return NO;
    int target;
    if ([action isEqual:@"toggle"]) target = before ? 0 : on;
    else if ([action isEqual:@"up"]) target = MIN(100, before + 15);
    // Unlike kb, stepping down stops at 1: at 0 the screen is black.
    else if ([action isEqual:@"down"]) target = before ? MAX(1, before - 15) : 0;
    else if ([action isEqual:@"help"] || [action isEqual:@"default"]) target = -1;
    else target = action.intValue;

    int after = before;
    if (target >= 0) {
        if (setBrightness(display, target / 100.0f)) return NO;
        // The reported level can lag the request briefly.
        for (int i = 0; (after = percent(display)) != target; i++) {
            if (i == 50) return NO;
            usleep(20000);
        }
    }
    printf("%d %d\n", before, after);
    return YES;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 3) return 2;
        void *lib = dlopen("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices", RTLD_NOW);
        if (lib) {
            canChange = dlsym(lib, "DisplayServicesCanChangeBrightness");
            getBrightness = dlsym(lib, "DisplayServicesGetBrightness");
            setBrightness = dlsym(lib, "DisplayServicesSetBrightness");
        }
        if (canChange && getBrightness && setBrightness) {
            CGDirectDisplayID display = findDisplay();
            if (display != kCGNullDirectDisplay && run(display, @(argv[1]), atoi(argv[2]))) return 0;
        }
        fprintf(stderr, "db: could not access or verify the display brightness\n");
        return 1;
    }
}
