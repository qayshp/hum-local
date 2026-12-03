package org.humlocal.scorelab.bridge;

import com.kolibree.kml.SupervisedCallback16;
import com.kolibree.kml.SupervisedResult16;
import java.util.function.Consumer;

public final class LiveCallback extends SupervisedCallback16 {
    private final Consumer<Object> receiver;

    public LiveCallback(Consumer<Object> receiver) {
        this.receiver = receiver;
    }

    @Override
    public void onSupervisedResult(SupervisedResult16 result) {
        // The result owns native data. The receiver copies its feedback immediately.
        receiver.accept(result);
    }
}
