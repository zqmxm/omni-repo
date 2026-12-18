package com.example.mockloc;

import java.util.Locale;

/**
 * WGS-84 / GCJ-02 / BD-09 坐标系转换。
 * 由 APK 反编译还原，已修正反编译器的常量显示问题，算法与标准 GCJ-02 一致。
 */
public final class Coordinates {

    private static final double A = 6378245.0;                       // 长半轴
    private static final double EE = 0.00669342162296594323;        // 偏心率平方
    private static final double PI = 3.1415926535897932384626;
    private static final double X_PI = PI * 3000.0 / 180.0;
    private static final double EARTH_M_PER_DEG = 111320.0;          // 每经度约米数

    private Coordinates() { }

    /** BD-09(百度) -> GCJ-02 */
    public static double[] bd2gcj(double lng, double lat) {
        double x = lng - 0.0065;
        double y = lat - 0.006;
        double z = Math.sqrt(x * x + y * y) - 0.00002 * Math.sin(y * X_PI);
        double theta = Math.atan2(y, x) - 0.000003 * Math.cos(x * X_PI);
        return new double[]{z * Math.cos(theta), z * Math.sin(theta)};
    }

    /** GCJ-02 -> BD-09 */
    public static double[] gcj2bd(double lng, double lat) {
        double z = Math.sqrt(lng * lng + lat * lat) + 0.00002 * Math.sin(lat * X_PI);
        double theta = Math.atan2(lat, lng) + 0.000003 * Math.cos(lng * X_PI);
        return new double[]{z * Math.cos(theta) + 0.0065, z * Math.sin(theta) + 0.006};
    }

    /** 两点近似距离（米），小范围内足够精确。 */
    public static double distanceMeters(double lat1, double lng1, double lat2, double lng2) {
        double dx = (lng1 - lng2) * EARTH_M_PER_DEG * Math.cos(Math.toRadians(lat1));
        double dy = (lat1 - lat2) * EARTH_M_PER_DEG;
        return Math.sqrt(dx * dx + dy * dy);
    }

    public static String fmt(double v) {
        return String.format(Locale.US, "%.6f", v);
    }

    /** GCJ-02 -> WGS-84（迭代反算，3 次收敛到厘米级）。 */
    public static double[] gcj2wgs(double lng, double lat) {
        if (outOfChina(lng, lat)) return new double[]{lng, lat};
        double wLng = lng, wLat = lat;
        for (int i = 0; i < 3; i++) {
            double[] g = wgs2gcj(wLng, wLat);
            wLng += lng - g[0];
            wLat += lat - g[1];
        }
        return new double[]{wLng, wLat};
    }

    public static boolean outOfChina(double lng, double lat) {
        return !(lng >= 72.004 && lng <= 137.8347 && lat >= 0.8293 && lat <= 55.8271);
    }

    private static double transformLat(double x, double y) {
        double ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x));
        ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0;
        ret += (20.0 * Math.sin(y * PI) + 40.0 * Math.sin(y / 3.0 * PI)) * 2.0 / 3.0;
        ret += (160.0 * Math.sin(y / 12.0 * PI) + 320 * Math.sin(y * PI / 30.0)) * 2.0 / 3.0;
        return ret;
    }

    private static double transformLng(double x, double y) {
        double ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x));
        ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0;
        ret += (20.0 * Math.sin(x * PI) + 40.0 * Math.sin(x / 3.0 * PI)) * 2.0 / 3.0;
        ret += (150.0 * Math.sin(x / 12.0 * PI) + 300.0 * Math.sin(x / 30.0 * PI)) * 2.0 / 3.0;
        return ret;
    }

    /** WGS-84 -> GCJ-02 */
    public static double[] wgs2gcj(double lng, double lat) {
        if (outOfChina(lng, lat)) return new double[]{lng, lat};
        double dLat = transformLat(lng - 105.0, lat - 35.0);
        double dLng = transformLng(lng - 105.0, lat - 35.0);
        double radLat = lat / 180.0 * PI;
        double magic = Math.sin(radLat);
        magic = 1 - EE * magic * magic;
        double sqrtMagic = Math.sqrt(magic);
        dLat = (dLat * 180.0) / ((A * (1 - EE)) / (magic * sqrtMagic) * PI);
        dLng = (dLng * 180.0) / (A / sqrtMagic * Math.cos(radLat) * PI);
        return new double[]{lng + dLng, lat + dLat};
    }
}
