package com.example.mockloc;
public final class Coordinates {
    private static final double A = 6378245.0;
    private static final double EE = 0.006693421622965943;
    private static final double PI = 3.141592653589793;
    private static final double X_PI = 52.35987755982988;

    private Coordinates()
    {
        return;
    }

    public static double[] bd2gcj(double p8, double p10)
    {
        double[] v10_1 = (p10 - 0.0065);
        double v8_3 = (p8 - 0.006);
        double v0_1 = (Math.sqrt(((v10_1 * v10_1) + (v8_3 * v8_3))) - (Math.sin((v8_3 * 52.35987755982988)) * 2e-05));
        double v8_2 = (Math.atan2(v8_3, v10_1) - (Math.cos((v10_1 * 52.35987755982988)) * 3e-06));
        double[] v10_6 = new double[2];
        v10_6[0] = (Math.sin(v8_2) * v0_1);
        v10_6[1] = (v0_1 * Math.cos(v8_2));
        return v10_6;
    }

    public static double distanceMeters(double p2, double p4, double p6, double p8)
    {
        return Math.sqrt((((((p4 - p8) * 111320.0) * Math.cos(Math.toRadians(p2))) * (((p4 - p8) * 111320.0) * Math.cos(Math.toRadians(p2)))) + (((p2 - p6) * 111320.0) * ((p2 - p6) * 111320.0))));
    }

    public static String fmt(double p1)
    {
        return String.format(java.util.Locale.US, "%.6f", new Object[] {Double.valueOf(p1)}));
    }

    public static double[] gcj2bd(double p8, double p10)
    {
        double v0_1 = (Math.sqrt(((p10 * p10) + (p8 * p8))) + (Math.sin((p8 * 52.35987755982988)) * 2e-05));
        double v8_2 = (Math.atan2(p8, p10) + (Math.cos((p10 * 52.35987755982988)) * 3e-06));
        double[] v10_5 = new double[2];
        v10_5[0] = ((Math.sin(v8_2) * v0_1) + 0.006);
        v10_5[1] = ((v0_1 * Math.cos(v8_2)) + 0.0065);
        return v10_5;
    }

    public static double[] gcj2wgs(double p11, double p13)
    {
        if (!com.example.mockloc.Coordinates.outOfChina(p11, p13)) {
            double v4 = p11;
            double v6 = p13;
            int v0_1 = 0;
            while (v0_1 < 3) {
                double v8_1 = com.example.mockloc.Coordinates.wgs2gcj(v4, v6);
                v4 += (p11 - v8_1[0]);
                v6 += (p13 - v8_1[1]);
                v0_1++;
            }
            double[] v11_1 = new double[2];
            v11_1[0] = v4;
            v11_1[1] = v6;
            return v11_1;
        } else {
            int v0_2 = new double[2];
            v0_2[0] = p11;
            v0_2[1] = p13;
            return v0_2;
        }
    }

    public static boolean outOfChina(double p2, double p4)
    {
        if ((p4 >= 72.004) && ((p4 <= 137.8347) && ((p2 >= 0.8293) && (p2 <= 55.8271)))) {
            boolean v2_2 = false;
        } else {
            v2_2 = true;
        }
        return v2_2;
    }

    private static double transformLat(double p16, double p18)
    {
        double v2_0 = (p16 * 2.0);
        double v2_4 = (p18 * 3.141592653589793);
        return ((((((((-0.044921875 + v2_0) + (p18 * 3.0)) + ((p18 * 0.2) * p18)) + ((0.1 * p16) * p18)) + (Math.sqrt(Math.abs(p16)) * 0.2)) + ((((Math.sin(((6.0 * p16) * 3.141592653589793)) * 20.0) + (Math.sin((v2_0 * 3.141592653589793)) * 20.0)) * 2.0) / 3.0)) + ((((Math.sin(v2_4) * 20.0) + (Math.sin(((p18 / 3.0) * 3.141592653589793)) * 40.0)) * 2.0) / 3.0)) + ((((Math.sin(((p18 / 12.0) * 3.141592653589793)) * 160.0) + (Math.sin((v2_4 / 30.0)) * 320.0)) * 2.0) / 3.0));
    }

    private static double transformLng(double p16, double p18)
    {
        double v8_4 = (p16 * 0.1);
        return ((((((((p16 + 300.0) + (p18 * 2.0)) + (v8_4 * p16)) + (v8_4 * p18)) + (Math.sqrt(Math.abs(p16)) * 0.1)) + ((((Math.sin(((6.0 * p16) * 3.141592653589793)) * 20.0) + (Math.sin(((p16 * 2.0) * 3.141592653589793)) * 20.0)) * 2.0) / 3.0)) + ((((Math.sin((p16 * 3.141592653589793)) * 20.0) + (Math.sin(((p16 / 3.0) * 3.141592653589793)) * 40.0)) * 2.0) / 3.0)) + ((((Math.sin(((p16 / 12.0) * 3.141592653589793)) * 150.0) + (Math.sin(((p16 / 30.0) * 3.141592653589793)) * 300.0)) * 2.0) / 3.0));
    }

    public static double[] wgs2gcj(double p20, double p22)
    {
        if (!com.example.mockloc.Coordinates.outOfChina(p20, p22)) {
            double v4_4 = (p22 - 105.0);
            double v6_7 = (p20 - 35.0);
            double v8_0 = com.example.mockloc.Coordinates.transformLat(v4_4, v6_7);
            double v4_0 = com.example.mockloc.Coordinates.transformLng(v4_4, v6_7);
            double v10_1 = ((p20 / 180.0) * 3.141592653589793);
            double v14_0 = Math.sin(v10_1);
            double v14_2 = (1.0 - ((0.006693421622965943 * v14_0) * v14_0));
            double v16_3 = Math.sqrt(v14_2);
            double v8_2 = ((v8_0 * 180.0) / ((6335552.717000426 / (v14_2 * v16_3)) * 3.141592653589793));
            double v4_2 = ((v4_0 * 180.0) / (((6378245.0 / v16_3) * Math.cos(v10_1)) * 3.141592653589793));
            double[] v0_1 = new double[2];
            v0_1[0] = (p20 + v8_2);
            v0_1[1] = (p22 + v4_2);
            return v0_1;
        } else {
            double[] v0_2 = new double[2];
            v0_2[0] = p20;
            v0_2[1] = p22;
            return v0_2;
        }
    }
}
