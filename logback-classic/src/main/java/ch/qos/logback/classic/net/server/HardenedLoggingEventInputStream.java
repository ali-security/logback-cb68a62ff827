package ch.qos.logback.classic.net.server;

import java.io.IOException;
import java.io.InputStream;
import java.io.ObjectInputStream;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;

import org.slf4j.helpers.BasicMarker;

import ch.qos.logback.classic.Level;
import ch.qos.logback.classic.Logger;
import ch.qos.logback.classic.spi.ClassPackagingData;
import ch.qos.logback.classic.spi.IThrowableProxy;
import ch.qos.logback.classic.spi.LoggerContextVO;
import ch.qos.logback.classic.spi.LoggerRemoteView;
import ch.qos.logback.classic.spi.LoggingEventVO;
import ch.qos.logback.classic.spi.StackTraceElementProxy;
import ch.qos.logback.classic.spi.ThrowableProxy;
import ch.qos.logback.classic.spi.ThrowableProxyVO;
import ch.qos.logback.core.net.HardenedObjectInputStream;

public class HardenedLoggingEventInputStream extends HardenedObjectInputStream {

    static final String ARRAY_PREFIX = "[L";

    private static final int DEPTH_LIMIT = 16;
    private static final int ARRAY_LIMIT = 10000;
    
    static public List<String> getWhilelist() {
        List<String> whitelist = new ArrayList<String>();
        whitelist.add(LoggingEventVO.class.getName());
        whitelist.add(LoggerContextVO.class.getName());
        whitelist.add(LoggerRemoteView.class.getName());
        whitelist.add(ThrowableProxyVO.class.getName());
        whitelist.add(BasicMarker.class.getName());
        whitelist.add(Level.class.getName());
        whitelist.add(Logger.class.getName());
        whitelist.add(StackTraceElement.class.getName());
        whitelist.add(StackTraceElement[].class.getName());
        whitelist.add(ThrowableProxy.class.getName());
        whitelist.add(ThrowableProxy[].class.getName());
        whitelist.add(IThrowableProxy.class.getName());
        whitelist.add(IThrowableProxy[].class.getName());
        whitelist.add(StackTraceElementProxy.class.getName());
        whitelist.add(StackTraceElementProxy[].class.getName());
        whitelist.add(ClassPackagingData.class.getName());

        return whitelist;
    }
   
    public HardenedLoggingEventInputStream(InputStream is) throws IOException {
        super(is, getWhilelist());
        initObjectFilter();
    }
    
    public HardenedLoggingEventInputStream(InputStream is, List<String> additionalAuthorizedClasses) throws IOException {
        this(is);
        super.addToWhitelist(additionalAuthorizedClasses);
    }

    /**
     * Sets the maxarray/maxdepth deserialization filter of the CVE-2023-6378 fix
     * on JDK 9 or higher. The filter is set here because logback-classic depends
     * on the public logback-core, whose HardenedObjectInputStream does not set
     * it. Reflection is used since the code is compiled for Java 6, where
     * java.io.ObjectInputFilter does not exist. If a filter is already set, for
     * example by a sealed logback-core, it is left as is. Before JDK 9 there is
     * no filter API, so no filter is set, as in the upstream 1.2.x fix.
     */
    private void initObjectFilter() {
        if (!isJDK9OrHigher()) {
            return;
        }
        try {
            Method getFilterMethod = ObjectInputStream.class.getMethod("getObjectInputFilter");
            if (getFilterMethod.invoke(this) != null) {
                return;
            }
            Class<?> oifClass = Class.forName("java.io.ObjectInputFilter");
            Class<?> oifConfigClass = Class.forName("java.io.ObjectInputFilter$Config");
            Method createFilterMethod = oifConfigClass.getMethod("createFilter", String.class);
            Object filter = createFilterMethod.invoke(null, "maxarray=" + ARRAY_LIMIT + ";maxdepth=" + DEPTH_LIMIT + ";");
            Method setFilterMethod = ObjectInputStream.class.getMethod("setObjectInputFilter", oifClass);
            setFilterMethod.invoke(this, filter);
        } catch (Exception e) {
            // the filter API could not be used; continue without a filter, as on JDK 8 and earlier
        }
    }

    private static boolean isJDK9OrHigher() {
        String javaVersion = System.getProperty("java.version", "");
        int version = 0;
        for (int i = 0; i < javaVersion.length(); i++) {
            char ch = javaVersion.charAt(i);
            if (Character.isDigit(ch)) {
                version = (version * 10) + (ch - '0');
            } else if (version == 1) {
                // "1.8.0_x" style version strings
                version = 0;
            } else {
                break;
            }
        }
        return version >= 9;
    }
}
