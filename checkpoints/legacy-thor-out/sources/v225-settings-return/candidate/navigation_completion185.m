#import <UIKit/UIKit.h>
#include "navigation_completion185.h"
#include "return225.h"

static void finish(void *ctx,navigation_observer observer,unsigned token,enum navigation_outcome outcome)
{
    if(observer)observer(ctx,outcome);
    if(token)return225_outcome(token,outcome);
}

void observe_navigation_completion(id owner, id target, bool pushing, bool animated,
                                  void *context, navigation_observer observer,unsigned return_token)
{
    if (!animated) {
        finish(context,observer,return_token,NAV_NOT_ANIMATED);
        return;
    }
    id<UIViewControllerTransitionCoordinator> coordinator = [(UIViewController *)owner transitionCoordinator];
    if (!coordinator || ![coordinator isAnimated]) {
        finish(context,observer,return_token,NAV_NO_COORDINATOR);
        return;
    }
    UITransitionContextViewControllerKey key = pushing ? UITransitionContextToViewControllerKey
                                                      : UITransitionContextFromViewControllerKey;
    if (!target || [coordinator viewControllerForKey:key] != target) {
        finish(context,observer,return_token,NAV_OTHER_TARGET);
        return;
    }
    if(!pushing && [coordinator isInteractive])return_token=return225_interactive(return_token);
    BOOL registered = [coordinator animateAlongsideTransition:nil
        completion:^(id<UIViewControllerTransitionCoordinatorContext> result) {
            finish(context,observer,return_token,[result isCancelled] ? NAV_CANCELLED : NAV_FINISHED);
        }];
    if (!registered)
        finish(context,observer,return_token,NAV_DECLINED);
}
