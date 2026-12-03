// SPDX-License-Identifier: MIT
#import <Foundation/Foundation.h>
#import <CoreGraphics/CGGeometry.h>
#import <objc/runtime.h>
#include <math.h>
#include <strings.h>
#include <string.h>

@interface NSObject (ThorKeyboardDock)
- (id)leftDockItem;
- (id)rightDockItem;
- (id)_globeDockItem;
- (id)button;
- (id)imageName;
- (id)identifier;
- (id)window;
- (id)superview;
- (CGRect)bounds;
- (CGRect)frame;
- (void)setFrame:(CGRect)frame;
- (CGRect)convertRect:(CGRect)rect fromView:(id)view;
- (CGRect)tapActionRegion;
- (void)setTapActionRegion:(CGRect)region;
- (BOOL)isDescendantOfView:(id)view;
- (void)addTarget:(id)target action:(SEL)action forControlEvents:(NSUInteger)events;
- (BOOL)isHidden;
- (BOOL)isEnabled;
- (BOOL)isUserInteractionEnabled;
- (CGFloat)alpha;
@end

extern void thor_dock_report(const char *, const char *, CGRect, CGRect, BOOL);
static void (*nativeLayout)(id, SEL);

extern void thor_globe_event(const char *, CGPoint);
static char repairedKey, observerKey;
static id (*nativeHit)(id, SEL, CGPoint, id);
static void (*nativeTap)(id, SEL, id, id);
static BOOL contains(CGRect r, CGPoint p) {
    return p.x >= r.origin.x && p.x < r.origin.x + r.size.width &&
        p.y >= r.origin.y && p.y < r.origin.y + r.size.height;
}
static BOOL usable(id button) {
    return button && ![button isHidden] && [button isEnabled] &&
        [button isUserInteractionEnabled] && [button alpha] >= .01;
}

@interface ThorDockEvents : NSObject
@end
@implementation ThorDockEvents
+ (void)globeReleased:(id)button {
    if (objc_getAssociatedObject([button superview], &repairedKey) == button)
        thor_globe_event("released", ((CGPoint){0,0}));
}
@end

static id dockHit(id dock, SEL cmd, CGPoint p, id event) {
    id native = nativeHit(dock, cmd, p, event);
    id button = objc_getAssociatedObject(dock, &repairedKey);
    if (!button || [button superview] != dock || ![dock window] || [dock isHidden] ||
        [dock alpha] < .01 || ![dock isUserInteractionEnabled] ||
        !usable(button) || !contains([button frame], p) || !contains([dock bounds], p)) return native;
    // Respect buttons, popovers and other actual hit views layered above the dock.
    if (!native || native == dock) {
        thor_globe_event("routed", p);
        return button;
    }
    if (native == button || ([native respondsToSelector:@selector(isDescendantOfView:)] &&
        [native isDescendantOfView:button])) thor_globe_event("native-hit", p);
    else thor_globe_event("other-hit", p);
    return native;
}
static void dockTap(id dock, SEL cmd, id button, id event) {
    if (button && button == objc_getAssociatedObject(dock, &repairedKey))
        thor_globe_event("native-action", ((CGPoint){0,0}));
    nativeTap(dock, cmd, button, event);
}

static const char *itemText(id text) {
    if (![text respondsToSelector:@selector(UTF8String)]) return "";
    return [text UTF8String] ?: "";
}

static BOOL identifiesGlobe(const char *text) {
    return strcasestr(text, "globe") || !strcasecmp(text, "international") ||
        !strcasecmp(text, "keyboard.switch.inputmode");
}

static void placeItem(id dock, id item, BOOL right, CGRect visible, CGFloat stripTop) {
    if (!item || ![item respondsToSelector:@selector(button)]) return;
    id button = [item button];
    if (!button || ![button respondsToSelector:@selector(isEnabled)] || [button superview] != dock) return;
    const char *name = [item respondsToSelector:@selector(identifier)] ? itemText([item identifier]) : "";
    const char *image = [item respondsToSelector:@selector(imageName)] ? itemText([item imageName]) : "";
    CGRect frame = [button frame];
    static unsigned observations, changes;
    if (observations < 12) {
        ++observations;
        thor_dock_report(name, image, frame, visible, NO);
    }
    if (!identifiesGlobe(name) && !identifiesGlobe(image) &&
        !([dock respondsToSelector:@selector(_globeDockItem)] && [dock _globeDockItem] == item)) return;
    if ([button isHidden] || ![button isEnabled] || ![button isUserInteractionEnabled] || [button alpha] < .01) return;
    CGFloat left = visible.origin.x, rightEdge = left + visible.size.width;
    CGFloat bottom = visible.origin.y + visible.size.height;
    if (frame.size.width >= 44 && frame.size.height >= 44 && frame.origin.x >= left &&
        frame.origin.x + frame.size.width <= rightEdge && frame.origin.y >= visible.origin.y &&
        frame.origin.y + frame.size.height <= bottom) return;
    CGFloat w = fmax(frame.size.width, 44), h = fmax(frame.size.height, 44);
    if (w > 88 || h > bottom - stripTop - 4) return;
    CGRect target = CGRectMake(right ? rightEdge - 16 - w : left + 16, fmax(stripTop, bottom - 10 - h), w, h);
    [button setFrame:target];
    objc_setAssociatedObject(dock, &repairedKey, button, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    // Some versions keep an independent button-local tap area after layout.
    // Replace only an empty area; UIKit retains ownership of all valid regions.
    if ([button respondsToSelector:@selector(tapActionRegion)] &&
        [button respondsToSelector:@selector(setTapActionRegion:)]) {
        CGRect region = [button tapActionRegion], local = [button bounds];
        if ((region.size.width <= 0 || region.size.height <= 0) &&
            local.size.width > 0 && local.size.height > 0) {
            [button setTapActionRegion:local];
            thor_globe_event("empty-region-filled", local.origin);
        }
    }
    if ([button respondsToSelector:@selector(addTarget:action:forControlEvents:)] &&
        !objc_getAssociatedObject(button, &observerKey)) {
        [button addTarget:[ThorDockEvents class] action:@selector(globeReleased:) forControlEvents:1u << 6];
        objc_setAssociatedObject(button, &observerKey, [ThorDockEvents class], OBJC_ASSOCIATION_ASSIGN);
    }
    if (changes < 12) {
        ++changes;
        thor_dock_report(name, image, frame, [button frame], YES);
    }
}

static void layoutDock(id dock, SEL command) {
    nativeLayout(dock, command);
    id previous = [[objc_getAssociatedObject(dock, &repairedKey) retain] autorelease];
    objc_setAssociatedObject(dock, &repairedKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    id window = [dock window];
    if (!window || [dock isHidden] || [dock alpha] < .01 || ![dock isUserInteractionEnabled]) return;
    CGRect bounds = [dock bounds], wb = [window bounds];
    // Only the full-width portrait dock of the Thor panel with its bottom accessory row.
    if (fabs(bounds.size.width - 480) > 1 || fabs(wb.size.width - bounds.size.width) > 1 ||
        wb.size.height <= wb.size.width || bounds.size.height < 240 || bounds.size.height > 390) return;
    CGRect clip = [dock convertRect:wb fromView:window];
    CGFloat left = fmax(bounds.origin.x, clip.origin.x), top = fmax(bounds.origin.y, clip.origin.y);
    CGFloat right = fmin(bounds.origin.x + bounds.size.width, clip.origin.x + clip.size.width);
    CGFloat bottom = fmin(bounds.origin.y + bounds.size.height, clip.origin.y + clip.size.height);
    CGFloat stripTop = fmax(top, bounds.origin.y + bounds.size.height - 58);
    if (right - left < 470 || bottom - stripTop < 48) return;
    CGRect visible = CGRectMake(left, top, right-left, bottom-top);
    if (previous && [previous superview] == dock && usable(previous)) {
        id items[] = {[dock respondsToSelector:@selector(leftDockItem)] ? [dock leftDockItem] : nil,
                      [dock respondsToSelector:@selector(rightDockItem)] ? [dock rightDockItem] : nil};
        for (unsigned i = 0; i < 2; ++i) {
            id item = items[i];
            if (![item respondsToSelector:@selector(button)] || [item button] != previous) continue;
            CGRect f = [previous frame];
            if (f.origin.y >= stripTop && f.origin.y + f.size.height <= bottom &&
                f.origin.x >= left && f.origin.x + f.size.width <= right &&
                [item respondsToSelector:@selector(identifier)] && identifiesGlobe(itemText([item identifier])))
                objc_setAssociatedObject(dock, &repairedKey, previous, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        }
    }
    if ([dock respondsToSelector:@selector(leftDockItem)]) placeItem(dock, [dock leftDockItem], NO, visible, stripTop);
    if ([dock respondsToSelector:@selector(rightDockItem)]) placeItem(dock, [dock rightDockItem], YES, visible, stripTop);
}

void thor_install_keyboard_dock(void) {
    Class dock = objc_lookUpClass("UIKeyboardDockView");
    SEL command = sel_registerName("layoutSubviews");
    Method method = dock ? class_getInstanceMethod(dock, command) : NULL;
    if (!method) return;
    nativeLayout = (void (*)(id, SEL))method_getImplementation(method);
    if (!class_addMethod(dock, command, (IMP)layoutDock, method_getTypeEncoding(method)))
        method_setImplementation(method, (IMP)layoutDock);
    SEL hit = sel_registerName("hitTest:withEvent:");
    Method hitMethod = class_getInstanceMethod(dock, hit);
    if (hitMethod) {
        nativeHit = (id (*)(id, SEL, CGPoint, id))method_getImplementation(hitMethod);
        if (!class_addMethod(dock, hit, (IMP)dockHit, method_getTypeEncoding(hitMethod)))
            method_setImplementation(hitMethod, (IMP)dockHit);
    }
    SEL tap = sel_registerName("_dockItemButtonWasTapped:withEvent:");
    Method tapMethod = class_getInstanceMethod(dock, tap);
    if (tapMethod && method_getNumberOfArguments(tapMethod) == 4) {
        nativeTap = (void (*)(id, SEL, id, id))method_getImplementation(tapMethod);
        if (!class_addMethod(dock, tap, (IMP)dockTap, method_getTypeEncoding(tapMethod)))
            method_setImplementation(tapMethod, (IMP)dockTap);
    }
}

