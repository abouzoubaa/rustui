// Opt-in local L1 instrumentation. No hook, event posting or capture by default.
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
#import <CoreGraphics/CoreGraphics.h>
#import <objc/runtime.h>
#import <mach/mach_time.h>
#import <dlfcn.h>
#import <sys/socket.h>
#import <sys/un.h>
#import <unistd.h>
#import "native_cpu.h"
typedef struct { uint64_t version; double hardware; uint64_t handler; uint64_t kind; int64_t window; uint64_t cg_timestamp; } NativeInfo;
static NativeInfo current;
static BOOL consumed;
static IMP original;
static NSMutableArray<NSDictionary *> *records;
static char version_key;
static BOOL physicalArmed;
static uint64_t physicalCount;
static int keysSocket = -1;

uint64_t g5_native_physical(int arm) {
 if(arm==1){physicalArmed=YES;physicalCount=0;}
 if(arm==0)physicalArmed=NO;
 return physicalCount;
}
static NSMutableDictionary<NSNumber *, NSNumber *> *pointerVersions;
static const uint64_t magic=0x4c31000000000000ULL;
static BOOL enabled(void){return [NSProcessInfo.processInfo.environment[@"RUSTUI_L1_NATIVE"] isEqualToString:@"1"];}
int g5_native_take(unsigned kind,NativeInfo *out){if(!enabled()||!current.version||consumed||current.kind!=kind)return 0;*out=current;consumed=YES;return 1;}
uint64_t g5_native_claim_key(void) {
 NativeInfo info;
 return g5_native_take(0,&info) ? info.version : 0;
}
#ifdef P2_MOTION_DRIVER
int g5_native_post(unsigned kind,uint64_t version,double x,double y);
#include "p2_motion_driver.h"
#endif
static void native_send(id self,SEL selector,NSEvent *event){
 const BOOL wheel=event.type==NSEventTypeScrollWheel;
 CGEventRef cg=(event.type==NSEventTypeKeyDown||event.type==NSEventTypeMouseMoved||wheel)?event.CGEvent:NULL;
 uint64_t data=cg?(uint64_t)CGEventGetIntegerValueField(cg,kCGEventSourceUserData):0;
 const BOOL pointer=event.type==NSEventTypeMouseMoved || event.type==NSEventTypeLeftMouseDragged;
 NSNumber *postedVersion=pointer?objc_getAssociatedObject(event,&version_key):nil;
 const uint64_t pointerTag=pointer?(uint64_t)event.eventNumber:0;
 if(pointer && !postedVersion) {
  // The run loop may reconstruct the posted NSEvent. Its timestamp survives
  // reconstruction even when AppKit replaces eventNumber and object identity.
  postedVersion=pointerVersions[@(llround(event.timestamp*1000000.0))];
 }
 if(postedVersion) {
  data=magic|postedVersion.unsignedLongLongValue;
  [pointerVersions removeObjectForKey:@(llround(event.timestamp*1000000.0))];
 }
 if ((pointerTag&0xffff0000ULL)==0x4c310000ULL) data=magic|(pointerTag&0xffffULL);
 if(physicalArmed && !data && event.type==NSEventTypeKeyDown && !event.isARepeat
       && (event.keyCode==7 || event.keyCode==51)) {
  data=magic|++physicalCount;
 }
#ifdef P2_MOTION_DRIVER
 if ((data&0xffff000000000000ULL)!=magic && pointer) {
  unsigned version=p2DragVersion(event);
  if (version) data=magic|version;
 }
#endif
 BOOL measured=(data&0xffff000000000000ULL)==magic && (event.type==NSEventTypeKeyDown || pointer || wheel);
 NativeInfo previous=current;BOOL previous_consumed=consumed;
 if(measured){current=(NativeInfo){data&0xffffffffULL,event.timestamp,mach_absolute_time(),event.type==NSEventTypeKeyDown?0:(wheel?5:1),event.windowNumber,cg?CGEventGetTimestamp(cg):0};consumed=NO;}
#ifdef P2_MOTION_DRIVER
 p2arrival(event,measured?current.version:0);
 if(measured) p2handled((unsigned)current.version,current.handler,event);
#endif
 BOOL timing_key = measured && current.kind == 0 && cpu_probe_enabled;
 uint64_t cpu_at_entry = timing_key ? cpu_handler_begin(current.version) : 0;
 ((void(*)(id,SEL,NSEvent *))original)(self,selector,event);
 uint64_t handler_end = measured ? mach_absolute_time() : 0;
 uint64_t cpu_delta = timing_key ? cpu_handler_end(cpu_at_entry) : 0;
 if (timing_key) cpu_record_handler(current.version, cpu_delta);
 if(measured){[records addObject:@{@"event":@"native",@"version":@(current.version),@"hardware_s":@(current.hardware),@"handler_mach":@(current.handler),@"handler_end_mach":@(handler_end),@"cg_timestamp_ns":@(current.cg_timestamp),@"window":@(current.window),@"kind":@(current.kind),@"consumed":@(consumed)}];current=previous;consumed=previous_consumed;}
}
int g5_native_post(unsigned kind,uint64_t version,double x,double y){
 if(!enabled())return 0;
 NSWindow *window=NSApp.keyWindow ?: NSApp.mainWindow; if(!window)return 0;
#ifdef P2_MOTION_DRIVER
 if (kind==11 || kind==12 || kind==13 || kind==14) return p2control(kind,window);
#endif
 if (kind == 10) {
  unichar code = (unichar)x;
  unsigned short key = code == NSLeftArrowFunctionKey ? 123 : code == NSRightArrowFunctionKey ? 124 :
                       code == 127 ? 51 : code == 10 ? 36 : code == 32 ? 49 : 0;
  if (code == 10) code = 13;
  NSString *characters = [NSString stringWithCharacters:&code length:1];
  for (NSNumber *type in @[@(NSEventTypeKeyDown), @(NSEventTypeKeyUp)]) {
   NSEvent *e = [NSEvent keyEventWithType:type.unsignedIntegerValue location:NSZeroPoint
                    modifierFlags:0 timestamp:CACurrentMediaTime() windowNumber:window.windowNumber
                    context:nil characters:characters charactersIgnoringModifiers:characters
                    isARepeat:NO keyCode:key];
   if (!e) return 0;
   [NSApp postEvent:e atStart:NO];
  }
  return 1;
 }
 if(kind==0){
  if(keysSocket>=0) {
   char request[64];
   int length=snprintf(request,sizeof(request),"%d %llu",getpid(),(unsigned long long)version);
   return send(keysSocket,request,(size_t)length,0)==length;
  }
  if(!CGPreflightPostEventAccess())return 0;
  CGKeyCode key=version%2?7:51;
  CGEventRef down=CGEventCreateKeyboardEvent(NULL,key,true),up=CGEventCreateKeyboardEvent(NULL,key,false);
  if(!down||!up){if(down)CFRelease(down);if(up)CFRelease(up);return 0;}
  CGEventSetIntegerValueField(down,kCGEventSourceUserData,(int64_t)(magic|version));
  CGEventPostToPid(getpid(),down);CGEventPostToPid(getpid(),up);CFRelease(down);CFRelease(up);return 1;
 }
 if(kind==5){
  // Posted-to-PID wheel events reach AppKit with window 0. Let the
  // WindowServer route the event at the active Lab window's location.
  if(!NSApp.isActive || !window.isKeyWindow)return 0;
  NSPoint local=NSMakePoint(x, NSHeight(window.contentView.bounds)/2);
  NSPoint screen=[window convertPointToScreen:local];
  CGPoint location=CGPointMake(screen.x,CGRectGetMaxY(CGDisplayBounds(CGMainDisplayID()))-screen.y);
  CGEventRef scroll=CGEventCreateScrollWheelEvent(NULL,kCGScrollEventUnitPixel,1,(int32_t)y);
  if(!scroll)return 0;
  CGEventSetLocation(scroll,location);
  CGEventSetIntegerValueField(scroll,kCGEventSourceUserData,(int64_t)(magic|version));
  CGEventPost(kCGHIDEventTap,scroll);
  CFRelease(scroll);
  return 1;
 }
 NSView *view=window.contentView;NSPoint p=NSMakePoint(x,view.isFlipped?y:view.bounds.size.height-y);
 p=[view convertPoint:p toView:nil];
 const BOOL targetHover=[NSProcessInfo.processInfo.environment[@"RUSTUI_L1_TARGET_HOVER"] isEqualToString:@"1"];
 if(kind==1 && !targetHover){
  NSPoint screen=[window convertPointToScreen:p];
  CGPoint location=CGPointMake(screen.x,CGDisplayBounds(CGMainDisplayID()).size.height-screen.y);
  CGEventRef move=CGEventCreateMouseEvent(NULL,kCGEventMouseMoved,location,kCGMouseButtonLeft);
  if(!move)return 0;
  CGEventSetIntegerValueField(move,kCGEventSourceUserData,(int64_t)(magic|version));
  CGEventPostToPid(getpid(),move);CFRelease(move);return 1;
 }
 if(kind==1)window.acceptsMouseMovedEvents=YES;
 // Explicitly name the target window: CGEventPostToPid drag events may reach
 // NSApp as window 0, bypassing the view and the actual drag state.
 NSEventType type=kind==1?NSEventTypeMouseMoved:kind==2?NSEventTypeLeftMouseDragged:kind==3?NSEventTypeLeftMouseDown:NSEventTypeLeftMouseUp;
 NSEvent *event=[NSEvent mouseEventWithType:type location:p modifierFlags:0 timestamp:CACurrentMediaTime()
                               windowNumber:window.windowNumber context:nil eventNumber:(NSInteger)(0x4c310000ULL|version)
                                 clickCount:1 pressure:kind==4?0:1];
 if(!event)return 0;
 if(kind==1 || kind==2) {
  pointerVersions[@(llround(event.timestamp*1000000.0))]=@(version);
  objc_setAssociatedObject(event,&version_key,@(version),OBJC_ASSOCIATION_RETAIN_NONATOMIC);
 }
 [NSApp postEvent:event atStart:NO];
 return 1;
}
static double fullscreenEnteredMs;
double g_fs1_entered_ms(void) { return fullscreenEnteredMs; }
static void flush(void){
 if (fullscreenEnteredMs) fprintf(stderr, "G_FS1_ENTER %.6f\n", fullscreenEnteredMs);
 mach_timebase_info_data_t b;mach_timebase_info(&b);fprintf(stderr,"L1_NATIVE {\"event\":\"clock\",\"numer\":%u,\"denom\":%u}\n",b.numer,b.denom);
 for(NSDictionary *r in records){NSData *d=[NSJSONSerialization dataWithJSONObject:r options:NSJSONWritingSortedKeys error:nil];fprintf(stderr,"L1_NATIVE %s\n",[[[NSString alloc]initWithData:d encoding:NSUTF8StringEncoding]UTF8String]);}
}
__attribute__((constructor)) static void install(void){
 if(!enabled())return;records=[NSMutableArray new];pointerVersions=[NSMutableDictionary new];atexit(flush);
 if (getenv("RUSTUI_G_FS1_SEQUENCE")) {
  [NSNotificationCenter.defaultCenter addObserverForName:NSWindowDidEnterFullScreenNotification object:nil queue:nil usingBlock:^(NSNotification *note) {
   fullscreenEnteredMs = NSDate.date.timeIntervalSince1970 * 1000.0;
  }];
 }
 cpu_startup();
 const char *keyPath=getenv("RUSTUI_L1_KEY_SOCKET");
 if(keyPath) {
  struct sockaddr_un address={.sun_family=AF_UNIX};
  if(strlen(keyPath)>=sizeof(address.sun_path))abort();
  strlcpy(address.sun_path,keyPath,sizeof(address.sun_path));
  keysSocket=socket(AF_UNIX,SOCK_DGRAM,0);
  if(keysSocket<0 || connect(keysSocket,(struct sockaddr *)&address,sizeof(address))<0)abort();
 }
 [NSNotificationCenter.defaultCenter addObserverForName:NSApplicationDidFinishLaunchingNotification object:nil queue:nil usingBlock:^(NSNotification*n){
  (void)n;Class cls=object_getClass(NSApp);SEL sel=@selector(sendEvent:);Method method=class_getInstanceMethod(cls,sel);original=method_getImplementation(method);
  if(!class_addMethod(cls,sel,(IMP)native_send,method_getTypeEncoding(method)))method_setImplementation(class_getInstanceMethod(cls,sel),(IMP)native_send);
  if([NSProcessInfo.processInfo.environment[@"RUSTUI_L1_LAB"]isEqualToString:@"1"] && [NSProcessInfo.processInfo.environment[@"RUSTUI_G5_PIXEL_CAPTURE"]isEqualToString:@"1"]){void(*start)(void)=dlsym(RTLD_DEFAULT,"g5_pixels_start");if(start)start();}
 }];
}
