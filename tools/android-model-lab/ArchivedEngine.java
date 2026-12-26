package org.humlocal.scorelab;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.res.AssetManager;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.content.res.loader.ResourcesLoader;
import android.content.res.loader.ResourcesProvider;
import android.os.ParcelFileDescriptor;
import dalvik.system.DexClassLoader;
import java.io.File;
import java.io.IOException;

final class ArchivedEngine {
    static final String KML = "com.kolibree.kml.";
    final ClassLoader sdk;
    private final Object model;
    private final Object weights;
    private final Object speed;
    private final Object angle;
    private final Object validator;

    static Resources loadResources(Context caller, File archive) throws IOException {
        // Vendor resource IDs stay in a managed context separate from the UI.
        Configuration configuration = new Configuration(caller.getResources().getConfiguration());
        Resources resources = caller.createConfigurationContext(configuration).getResources();
        ResourcesLoader loader = new ResourcesLoader();
        try (ParcelFileDescriptor descriptor = ParcelFileDescriptor.open(archive, ParcelFileDescriptor.MODE_READ_ONLY)) {
            loader.addProvider(ResourcesProvider.loadFromApk(descriptor));
        }
        resources.addLoaders(loader);
        return resources;
    }

    ArchivedEngine(Context caller, File input, File archive, Resources resources) throws Exception {
        sdk = new DexClassLoader(archive.getPath(), null, input.getPath(), caller.getClassLoader());
        Class<?> kml = sdk.loadClass(KML + "Kml");
        kml.getMethod("init").invoke(kml.getField("INSTANCE").get(null));

        // Share only archived resources. Keep the lab's package, files and permissions.
        Context resourceContext = new ContextWrapper(caller.getApplicationContext()) {
            @Override
            public Resources getResources() {
                return resources;
            }
            @Override
            public AssetManager getAssets() {
                return resources.getAssets();
            }
            @Override
            public Context getApplicationContext() {
                return this;
            }
        };
        Class<?> contextClass = sdk.loadClass("c9.a");
        Class<?> resourceProvider = sdk.loadClass("p21.b");
        Class<?> modelClass = sdk.loadClass("if0.i");
        Object context = contextClass.getConstructor(Context.class).newInstance(resourceContext);
        Object provider = resourceProvider.getConstructor().newInstance();
        model = modelClass.getField("Y").get(null);
        if (!(model instanceof Enum<?>) || !((Enum<?>) model).name().equals("HUM_ELECTRIC")) {
            throw new IllegalStateException("Unexpected brush model");
        }
        Class<?>[] modelArgs = {contextClass, resourceProvider, modelClass};
        weights = sdk.loadClass("zu0.l").getConstructor(modelArgs).newInstance(context, provider, model);
        speed = sdk.loadClass("zu0.i").getConstructor(modelArgs).newInstance(context, provider, model);
        angle = sdk.loadClass("wo0.b").getConstructor(contextClass, resourceProvider)
                .newInstance(context, provider);
        validator = sdk.loadClass("zu0.s").getConstructor(modelArgs).newInstance(context, provider, model);
    }

    Object storedProcessor() throws Exception {
        return sdk.loadClass("ut0.c")
                .getMethod("c", sdk.loadClass("zu0.j"), sdk.loadClass("zu0.g"),
                           sdk.loadClass("wo0.a"), sdk.loadClass("zu0.q"))
                .invoke(null, weights, speed, angle, validator);
    }

    Object liveProcessor() throws Exception {
        Class<?> chars = sdk.loadClass(KML + "CharVector");
        Object emptyCalibration = chars.getConstructor(char[].class).newInstance((Object) new char[0]);
        Class<?> processor = sdk.loadClass(KML + "SupervisedBrushingAppContext16");
        return processor.getConstructor(sdk.loadClass(KML + "ShortVector"), String.class, String.class,
                                        chars, String.class, String.class, boolean.class)
                .newInstance(call(weights, "a"), call(angle, "a"), call(speed, "a"),
                             emptyCalibration, call(validator, "b"), call(validator, "a"), call(model, "i"));
    }

    Object freeProcessor() throws Exception {
        return sdk.loadClass(KML + "FreeBrushingAppContext")
                .getConstructor(sdk.loadClass(KML + "ShortVector"), String.class, String.class,
                                String.class, boolean.class)
                .newInstance(call(weights, "a"), call(angle, "a"), call(speed, "a"),
                             call(validator, "b"), call(model, "i"));
    }

    Object angleProcessor() throws Exception {
        return sdk.loadClass(KML + "AnglesAndSpeedAppContext")
                .getConstructor(String.class, String.class, String.class)
                .newInstance(call(validator, "b"), call(angle, "a"), call(speed, "a"));
    }

    static Object call(Object object, String method) throws Exception {
        return object.getClass().getMethod(method).invoke(object);
    }
}
