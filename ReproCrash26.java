import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * Variant of Repro.java without the loop over the copied list: same wrong result on JDK 24/25, SIGSEGV in
 * ConnectionGraph::find_inst_mem on JDK 26.0.2.1 while compiling test().
 *
 *   javac ReproCrash26.java && java ReproCrash26      (exit code 97 = wrong result)
 */
public class ReproCrash26 {
    static final Object VALUE = new Object();
    static Object sink;
    static long counter;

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
        sink = Long.toString(counter++);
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
