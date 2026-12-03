import com.microsoft.graph.core.models.UploadSession;
import com.microsoft.graph.core.tasks.LargeFileUploadTask;
import com.microsoft.kiota.authentication.AnonymousAuthenticationProvider;
import com.microsoft.kiota.http.OkHttpRequestAdapter;
import com.microsoft.kiota.serialization.JsonParseNodeFactory;
import com.microsoft.kiota.serialization.ParseNode;
import com.microsoft.kiota.serialization.ParseNodeFactoryRegistry;
import com.microsoft.kiota.serialization.Parsable;
import com.microsoft.kiota.serialization.SerializationWriter;
import java.io.ByteArrayInputStream;
import java.time.OffsetDateTime;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Protocol;
import okhttp3.Response;
import okhttp3.ResponseBody;

/**
 * Step 1: the real Microsoft Graph core / Kiota / OkHttp jars, no network, no TLS, one thread.
 * An OkHttp interceptor answers every slice PUT locally (202 for intermediate slices, 201 for the last one).
 * Exits with 1 at the first NullPointerException thrown from UploadResponseHandler.
 */
public class Step1 {
    static final int SLICE = 320 * 1024;
    static final byte[] FILE = new byte[2 * SLICE];

    public static void main(String[] args) throws Exception {
        long maxUploads = args.length > 0 ? Long.parseLong(args[0]) : 200_000;
        ParseNodeFactoryRegistry.defaultInstance.contentTypeAssociatedFactories.put("application/json", new JsonParseNodeFactory());
        OkHttpClient client = new OkHttpClient.Builder()
                .addInterceptor(chain -> {
                    String range = chain.request().header("Content-Range"); // bytes a-b/total
                    String[] parts = range.substring(6).split("[-/]");
                    long end = Long.parseLong(parts[1]);
                    long total = Long.parseLong(parts[2]);
                    boolean last = end + 1 >= total;
                    String json = last
                            ? "{\"id\":\"item\",\"name\":\"f\",\"size\":" + total + "}"
                            : "{\"expirationDateTime\":\"2099-01-01T00:00:00Z\",\"nextExpectedRanges\":[\"" + (end + 1) + "-\"]}";
                    return new Response.Builder()
                            .request(chain.request())
                            .protocol(Protocol.HTTP_1_1)
                            .code(last ? 201 : 202)
                            .message(last ? "Created" : "Accepted")
                            .body(ResponseBody.create(json, MediaType.get("application/json")))
                            .build();
                })
                .build();
        OkHttpRequestAdapter adapter = new OkHttpRequestAdapter(new AnonymousAuthenticationProvider(), null, null, client);

        for (long i = 1; i <= maxUploads; i++) {
            UploadSession session = new UploadSession();
            session.setUploadUrl("https://example.invalid/upload/" + i);
            session.setExpirationDateTime(OffsetDateTime.now().plusHours(1));
            session.setNextExpectedRanges(Collections.singletonList("0-"));
            try {
                LargeFileUploadTask<Item> task = new LargeFileUploadTask<>(
                        adapter, session, new ByteArrayInputStream(FILE), FILE.length, SLICE, Item::create);
                task.upload();
            } catch (Exception e) {
                Throwable t = e;
                while (t != null && !(t instanceof NullPointerException)) t = t.getCause();
                if (t != null) {
                    System.out.println("NPE at upload #" + i);
                    t.printStackTrace(System.out);
                    System.exit(97);
                }
                throw e;
            }
            if (i % 20_000 == 0) System.out.println("ok " + i);
        }
        System.out.println("PASS " + maxUploads + " uploads");
    }

    public static class Item implements Parsable {
        Map<String, Object> additionalData = new HashMap<>();

        static Item create(ParseNode node) {
            return new Item();
        }

        @Override
        public Map<String, Consumer<ParseNode>> getFieldDeserializers() {
            return new HashMap<>();
        }

        @Override
        public void serialize(SerializationWriter writer) {
        }
    }
}
