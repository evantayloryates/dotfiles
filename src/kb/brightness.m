#import <Foundation/Foundation.h>
#include <dlfcn.h>
#include <signal.h>

// Private CoreBrightness API. Keyboard IDs vary between machines and boots.
@protocol KeyboardBrightness
- (NSArray<NSNumber *> *)copyKeyboardBacklightIDs;
- (BOOL)isKeyboardBuiltIn:(uint64_t)key;
- (BOOL)isBacklightDimmedOnKeyboard:(uint64_t)key;
- (BOOL)isBacklightSaturatedOnKeyboard:(uint64_t)key;
- (BOOL)suspendIdleDimming:(BOOL)suspend forKeyboard:(uint64_t)key;
- (float)brightnessForKeyboard:(uint64_t)key;
- (BOOL)setBrightness:(float)brightness forKeyboard:(uint64_t)key;
@end

// In bright surroundings macOS accepts a new level but keeps the light off.
static BOOL saturated = NO;

static int percent(float brightness) {
    if (!(brightness >= 0 && brightness <= 1)) return -1;
    return brightness == 0 ? 0 : MAX(1, (int)lroundf(100 * brightness));
}

static BOOL run(id<KeyboardBrightness> client, uint64_t key, NSString *action, int on) {
    // During idle dimming even brightnessForKeyboard: reads zero. Temporarily
    // lift that override, keeping termination signals pending until restored.
    sigset_t blocked, old;
    sigemptyset(&blocked);
    sigaddset(&blocked, SIGINT);
    sigaddset(&blocked, SIGTERM);
    sigaddset(&blocked, SIGHUP);
    sigprocmask(SIG_BLOCK, &blocked, &old);
    BOOL dimmed = [client isBacklightDimmedOnKeyboard:key];
    BOOL restored = YES;
    int before = -1, after = -1;
    @try {
        if (dimmed && ![client suspendIdleDimming:YES forKeyboard:key]) return NO;
        before = percent([client brightnessForKeyboard:key]);
        if (before < 0) return NO;
        int target;
        if ([action isEqual:@"toggle"]) target = before ? 0 : on;
        else if ([action isEqual:@"up"]) target = MIN(100, before + 15);
        else if ([action isEqual:@"down"]) target = before >= 15 ? before - 15 : before > 1;
        else if ([action isEqual:@"help"] || [action isEqual:@"default"]) target = -1;
        else target = action.intValue;

        after = before;
        if (target >= 0) {
            if (![client setBrightness:target / 100.0f forKeyboard:key]) return NO;
            after = percent([client brightnessForKeyboard:key]);
            if (after != target) {
                saturated = after == 0 && [client isBacklightSaturatedOnKeyboard:key];
                return NO;
            }
        }
    } @finally {
        if (dimmed) restored = [client suspendIdleDimming:NO forKeyboard:key];
        sigprocmask(SIG_SETMASK, &old, NULL);
    }
    if (!restored) return NO;
    printf("%d %d\n", before, after);
    return YES;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 3) return 2;
        dlopen("/System/Library/PrivateFrameworks/CoreBrightness.framework/CoreBrightness", RTLD_NOW);
        @try {
            id<KeyboardBrightness> client = [NSClassFromString(@"KeyboardBrightnessClient") new];
            for (NSNumber *number in [client copyKeyboardBacklightIDs]) {
                uint64_t key = number.unsignedLongLongValue;
                if ([client isKeyboardBuiltIn:key]) {
                    if (run(client, key, @(argv[1]), atoi(argv[2]))) return 0;
                    if (saturated) {
                        puts("saturated");
                        return 1;
                    }
                    break;
                }
            }
        } @catch (NSException *exception) {
            fprintf(stderr, "kb: %s\n", exception.reason.UTF8String);
        }
        fprintf(stderr, "kb: could not access or verify the built-in keyboard backlight\n");
        return 1;
    }
}
