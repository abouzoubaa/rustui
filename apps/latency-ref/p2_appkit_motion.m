#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
extern int g5_native_post(unsigned, uint64_t, double, double);

@interface P2Board : NSView
@end
@implementation P2Board
- (BOOL)isFlipped {
  return YES;
}
@end

@interface P2Card : NSView
@property NSPoint grab;
@end
@implementation P2Card
- (void)mouseDown:(NSEvent *)e {
  NSPoint p = [self.superview convertPoint:e.locationInWindow fromView:nil];
  self.grab = NSMakePoint(p.x - self.frame.origin.x, p.y - self.frame.origin.y);
}
- (void)mouseDragged:(NSEvent *)e {
  NSPoint p = [self.superview convertPoint:e.locationInWindow fromView:nil];
  [self setFrameOrigin:NSMakePoint(p.x - self.grab.x, p.y - self.grab.y)];
}
@end

@interface P2Rows : NSView
@end
@implementation P2Rows
- (BOOL)isFlipped {
  return YES;
}
- (BOOL)isOpaque {
  return YES;
}
- (void)drawRect:(NSRect)dirty {
  for (int i = MAX(0, (int)floor(NSMinY(dirty) / 24));
       i < MIN(1000, (int)ceil(NSMaxY(dirty) / 24)); i++) {
    [[NSColor colorWithSRGBRed:(16 + 32 * (i & 7)) / 255.
                         green:(16 + 32 * ((i >> 3) & 7)) / 255.
                          blue:(16 + 32 * ((i >> 6) & 7)) / 255.
                         alpha:1] setFill];
    NSRectFill(NSMakeRect(0, 24 * i, NSWidth(self.bounds), 24));
    [[NSString stringWithFormat:@"%06d  G0 log record", i]
           drawAtPoint:NSMakePoint(2, 24 * i + 3)
        withAttributes:@{NSForegroundColorAttributeName : NSColor.whiteColor}];
  }
}
@end

@interface P2Delegate : NSObject <NSApplicationDelegate>
@property(strong) NSWindow *window;
@end
@implementation P2Delegate
- (void)pulse {
  if (!g5_native_post(12, 0, 0, 0)) {
    [NSApp terminate:nil];
    return;
  }
  BOOL regular = [NSProcessInfo.processInfo.environment[@"RUSTUI_P2_DRIVER"]
      isEqualToString:@"regular"];
  // Match G0's posted policy: one sample, then a relative background timer
  // before the next main-thread wake. The regular source uses absolute
  // deadlines.
  dispatch_after(
      dispatch_time(DISPATCH_TIME_NOW, regular ? 250000000 : 1000000000 / 120),
      dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        dispatch_async(dispatch_get_main_queue(), ^{
          [self pulse];
        });
      });
}
- (void)applicationDidFinishLaunching:(NSNotification *)n {
  NSRect rect = NSMakeRect(0, 0, 1200, 800);
  self.window = [[NSWindow alloc]
      initWithContentRect:rect
                styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
                  backing:NSBackingStoreBuffered
                    defer:NO];
  self.window.title = @"P2 AppKit motion";
  P2Board *board = [[P2Board alloc] initWithFrame:rect];
  self.window.contentView = board;
  if ([NSProcessInfo.processInfo.environment[@"RUSTUI_P2_SCENE"]
          isEqualToString:@"drag"]) {
    for (int moving = 0; moving < 2; moving++) {
      NSView *v =
          moving
              ? [[P2Card alloc] initWithFrame:NSMakeRect(112, 112, 200, 120)]
              : [[NSView alloc] initWithFrame:NSMakeRect(392, 252, 200, 120)];
      v.wantsLayer = YES;
      v.layer.backgroundColor =
          [NSColor colorWithSRGBRed:(moving ? 66. : 120.) / 255
                              green:(moving ? 132. : 148.) / 255
                               blue:(moving ? 214. : 152.) / 255
                              alpha:1]
              .CGColor;
      [board addSubview:v];
    }
  } else {
    NSScrollView *s =
        [[NSScrollView alloc] initWithFrame:NSInsetRect(rect, 32, 32)];
    s.hasVerticalScroller = NO;
    s.verticalScrollElasticity = NSScrollElasticityNone;
    s.documentView = [[P2Rows alloc]
        initWithFrame:NSMakeRect(0, 0, NSWidth(s.bounds), 24000)];
    [board addSubview:s];
    [s.contentView scrollToPoint:NSZeroPoint];
    [s reflectScrolledClipView:s.contentView];
  }
  [self.window center];
  [self.window makeKeyAndOrderFront:nil];
  [NSApp activateIgnoringOtherApps:YES];
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 2 * NSEC_PER_SEC),
                 dispatch_get_main_queue(), ^{
                   if (!g5_native_post(11, 0, 0, 0))
                     abort();
                   [self pulse];
                 });
}
@end
int main(int argc, const char **argv) {
  @autoreleasepool {
    if (argc == 2 && !strcmp(argv[1], "--probe"))
      return 0;
    NSApplication *app = NSApplication.sharedApplication;
    [app setActivationPolicy:NSApplicationActivationPolicyRegular];
    __attribute__((objc_precise_lifetime)) P2Delegate *delegate =
        [P2Delegate new];
    app.delegate = delegate;
    [app run];
    (void)delegate;
  }
  return 0;
}
