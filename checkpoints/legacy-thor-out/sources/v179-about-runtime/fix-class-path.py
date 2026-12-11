from pathlib import Path
p = Path("about_trace18.c")
s = p.read_text()
s = s.replace("/System/Library/PrivateFrameworks/GeneralSettingsUI.framework/GeneralSettingsUI",
              "/System/Library/PrivateFrameworks/Settings/GeneralSettingsUI.framework/GeneralSettingsUI")
old = '''    Class source = objc_lookUpClass("PSGAboutDataSource");
    const char *path = source ? class_getImageName(source) : NULL;
    if (!path || strcmp(path, "/System/Library/PrivateFrameworks/Settings/GeneralSettingsUI.framework/GeneralSettingsUI")) {
        atomic_flag_clear_explicit(&installing, memory_order_release);
        return;
    }

    static const IMP observers[] = {'''
new = '''    Class source = objc_lookUpClass("PSGAboutDataSource");
    Class controller = objc_lookUpClass("PSGAboutController");
    const char *image = "/System/Library/PrivateFrameworks/Settings/GeneralSettingsUI.framework/GeneralSettingsUI";
    const char *source_image = source ? class_getImageName(source) : NULL;
    const char *controller_image = controller ? class_getImageName(controller) : NULL;
    if (!source_image || !controller_image ||
        strcmp(source_image, image) || strcmp(controller_image, image)) {
        atomic_flag_clear_explicit(&installing, memory_order_release);
        return;
    }

    static const IMP observers[] = {'''
assert old in s
s = s.replace(old, new)
s = s.replace('    Class super = class_getSuperclass(source);\n', '')
s = s.replace('''        Method method = class_getInstanceMethod(source, selector);
        if (method && method == class_getInstanceMethod(super, selector))''',
              '''        Class owner = i >= ABOUT_WILL_APPEAR ? controller : source;
        Method method = class_getInstanceMethod(owner, selector);
        if (method && method == class_getInstanceMethod(class_getSuperclass(owner), selector))''')
p.write_text(s)
p = Path("about-trace-test.c")
s = p.read_text()
s = s.replace("/System/Library/PrivateFrameworks/GeneralSettingsUI.framework/GeneralSettingsUI",
              "/System/Library/PrivateFrameworks/Settings/GeneralSettingsUI.framework/GeneralSettingsUI")
s = s.replace('''    assert(class_addMethod(cls, sel_registerName("viewWillAppear:"), (IMP)native_will, "v@:B"));
    assert(class_addMethod(cls, sel_registerName("viewDidDisappear:"), (IMP)native_did, "v@:c"));
    objc_registerClassPair(cls);''',
'''    Class controller = objc_allocateClassPair(parent, "PSGAboutController", 0);
    assert(controller);
    assert(class_addMethod(controller, sel_registerName("viewWillAppear:"), (IMP)native_will, "v@:B"));
    assert(class_addMethod(controller, sel_registerName("viewDidDisappear:"), (IMP)native_did, "v@:c"));
    objc_registerClassPair(cls);
    objc_registerClassPair(controller);''')
s = s.replace('''    observe_will_appear(object, sel_registerName("viewWillAppear:"), YES);
    observe_did_disappear(object, sel_registerName("viewDidDisappear:"), NO);''',
'''    id view = class_createInstance(controller, 0);
    IMP will = class_getMethodImplementation(controller, sel_registerName("viewWillAppear:"));
    IMP did = class_getMethodImplementation(controller, sel_registerName("viewDidDisappear:"));
    assert(will == (IMP)observe_will_appear && did == (IMP)observe_did_disappear);
    ((void (*)(id, SEL, BOOL))will)(view, sel_registerName("viewWillAppear:"), YES);
    ((void (*)(id, SEL, BOOL))did)(view, sel_registerName("viewDidDisappear:"), NO);''')
p.write_text(s)

