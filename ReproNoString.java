import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * C2 returns a stale field value: test() reads holder.value == null right after having written it.
 *
 *   javac ReproNoString.java && java ReproNoString      (exit code 97 = wrong result)
 */
public class ReproNoString {
    static final Object VALUE = new Object();

    public static void main(String[] args) {
        long max = args.length > 0 ? Long.parseLong(args[0]) : 20_000_000;
        for (long i = 1; i <= max; i++) {
            if (test() == null) {
                System.out.println("FAIL: holder.value read back as null right after being written, iteration " + i);
                System.exit(97);
            }
        }
        System.out.println("PASS: " + max + " iterations");
    }

    static Object test() {
        Holder holder = new Holder();
        Request request = new Request();
        request.set(holder);
        request.holder.value = VALUE;
        return holder.value;
    }
}

class Holder {
    Object value;
}

class Request {
    Holder holder;

    void set(Holder holder) {
        List<Holder> copy = new ArrayList<>(Arrays.asList(holder));
        this.holder = copy.get(0);
    }
}
