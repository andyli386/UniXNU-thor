#import <Foundation/Foundation.h>
#import <CoreGraphics/CGGeometry.h>
#include <assert.h>

@interface View : NSObject
@property CGRect bounds, frame;
@property(nonatomic, weak) View *window, *superview;
@property(nonatomic, getter=isEnabled) BOOL enabled;
@property(nonatomic, getter=isHidden) BOOL hidden;
@property(nonatomic, getter=isUserInteractionEnabled) BOOL userInteractionEnabled;
@property CGFloat alpha;
@property CGRect visible, tapActionRegion;
@end
@implementation View
- (instancetype)init { if ((self = [super init])) { _alpha=1; _enabled=YES; _userInteractionEnabled=YES; } return self; }
- (CGRect)convertRect:(CGRect)rect fromView:(id)view { assert(view == self.window && rect.size.width == 480); return self.visible; }
@end

@interface Item : NSObject
@property(nonatomic, strong) View *button;
@property(nonatomic, copy) NSString *identifier, *imageName;
@end
@implementation Item
@end

@interface UIKeyboardDockView : View
@property(nonatomic, strong) Item *leftDockItem, *rightDockItem;
@property unsigned layouts, tapped;
@property(nonatomic, strong) View *originalHit;
@end
@implementation UIKeyboardDockView
- (id)hitTest:(CGPoint)p withEvent:(id)event { (void)p; (void)event; return self.originalHit; }
- (void)_dockItemButtonWasTapped:(id)b withEvent:(id)e { (void)b; (void)e; ++_tapped; }
- (void)layoutSubviews { ++_layouts; }
@end

static Item *makeItem(View *parent, NSString *name, CGFloat anchor) {
    Item *item = [Item new];
    item.identifier=name;
    item.button=[View new];
    item.button.superview=parent;
    item.button.bounds=CGRectMake(0,0,44,44);
    item.button.frame=CGRectMake(anchor,276,0,0);
    return item;
}

int main(void) {
    @autoreleasepool {
        View *window = [View new];
        window.bounds=CGRectMake(0,0,480,1066);
        UIKeyboardDockView *dock=[UIKeyboardDockView new];
        dock.window=window;
        dock.bounds=dock.visible=CGRectMake(0,0,480,301);
        Item *left=makeItem(dock,@"Globe",0), *right=makeItem(dock,@"dictation",480);
        dock.leftDockItem=left;
        dock.rightDockItem=right;
        [dock layoutSubviews];
        CGRect frame=left.button.frame;
        assert(dock.layouts == 1 && frame.origin.x == 16 && frame.origin.y == 247 && frame.size.width == 44);
        assert(right.button.frame.size.width == 0);
        CGPoint center=CGPointMake(38,275);
        assert([dock hitTest:center withEvent:nil] == left.button);
        assert(left.button.tapActionRegion.size.width==44);
        assert([dock hitTest:CGPointMake(38,248) withEvent:nil] == left.button);
        assert(![dock hitTest:CGPointMake(38,295) withEvent:nil]);
        assert(![dock hitTest:CGPointMake(38,220) withEvent:nil]);
        dock.originalHit=right.button;
        assert([dock hitTest:center withEvent:nil] == right.button);
        dock.originalHit=nil;
        left.button.enabled=NO;
        assert(![dock hitTest:center withEvent:nil]);
        left.button.enabled=YES;
        [dock _dockItemButtonWasTapped:left.button withEvent:nil];
        assert(dock.tapped==1);
        left.button.frame=CGRectMake(30,250,48,46);
        [dock layoutSubviews];
        assert(left.button.frame.origin.x == 30 && left.button.frame.size.width == 48);
        left.identifier=@"emoji";
        left.button.frame=CGRectMake(0,276,0,0);
        right.identifier=@"alternate";
        right.imageName=@"keyboard.globe";
        right.button.hidden=YES;
        [dock layoutSubviews];
        assert(left.button.frame.size.width == 0 && right.button.frame.size.width == 0);
        right.button.hidden=NO;
        right.button.enabled=NO;
        [dock layoutSubviews];
        assert(right.button.frame.size.width == 0);
        right.button.enabled=YES;
        dock.bounds=CGRectMake(0,0,300,301);
        [dock layoutSubviews];
        assert(right.button.frame.size.width == 0);
        dock.bounds=CGRectMake(0,0,480,301);
        dock.visible=CGRectMake(0,0,480,260);
        [dock layoutSubviews];
        assert(right.button.frame.size.width == 0);
        dock.visible=CGRectMake(0,0,480,294);
        [dock layoutSubviews];
        assert(right.button.frame.origin.x == 420 && right.button.frame.origin.y == 243 && right.button.frame.size.width == 44);
        puts("PASS: both edges, native layout, healthy frame, clipped window, floating dock, hidden, disabled and non-globe controls");
    }
}

