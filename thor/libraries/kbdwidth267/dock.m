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
- (BOOL)isHidden;
- (BOOL)isEnabled;
- (BOOL)isUserInteractionEnabled;
- (CGFloat)alpha;
@end

extern void thor_dock_report(const char *, const char *, CGRect, CGRect, BOOL);
static void (*nativeLayout)(id, SEL);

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
    CGRect target = CGRectMake(right ? rightEdge - 16 - w : left + 16, bottom - 4 - h, w, h);
    [button setFrame:target];
    if (changes < 12) {
        ++changes;
        thor_dock_report(name, image, frame, [button frame], YES);
    }
}

static void layoutDock(id dock, SEL command) {
    nativeLayout(dock, command);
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
}

