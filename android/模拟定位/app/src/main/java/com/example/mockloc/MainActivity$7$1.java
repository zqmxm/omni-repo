package com.example.mockloc;
 class MainActivity$7$1 implements android.view.View$OnClickListener {
    final synthetic com.example.mockloc.MainActivity$7 this$1;

    MainActivity$7$1(com.example.mockloc.MainActivity$7 p1)
    {
        this.this$1 = p1;
        return;
    }

    public void onClick(android.view.View p9)
    {
        try {
            String v0_1 = Double.parseDouble(this.this$1.val$etLat.getText().toString().trim());
            String v2_5 = Double.parseDouble(this.this$1.val$etLng.getText().toString().trim());
        } catch (String v0) {
            android.widget.Toast.makeText(this.this$1.this$0, "\u8bf7\u586b\u5b8c\u6574\u7eac\u5ea6\u548c\u7ecf\u5ea6", 0).show();
            return;
        }
        if ((Math.abs(v0_1) <= 90.0) && (Math.abs(v2_5) <= 180.0)) {
            this.this$1.this$0.getSharedPreferences("mockloc", 0).edit().putBoolean("custom", 1).putLong("gcj_lat", Double.doubleToLongBits(v0_1)).putLong("gcj_lng", Double.doubleToLongBits(v2_5)).apply();
            com.example.mockloc.MainActivity.access$700(this.this$1.this$0);
            com.example.mockloc.MainActivity.access$800(this.this$1.this$0);
            this.this$1.val$dlg.dismiss();
            if (com.example.mockloc.MainActivity.access$300(this.this$1.this$0)) {
                com.example.mockloc.MainActivity.access$900(this.this$1.this$0);
                com.example.mockloc.MainActivity.access$1000(this.this$1.this$0).setText("\u76ee\u6807\u70b9\u5df2\u66f4\u65b0\uff0c\u5b9a\u4f4d\u5df2\u91cd\u65b0\u6ce8\u5165");
            }
            return;
        } else {
            android.widget.Toast.makeText(this.this$1.this$0, "\u7eac\u5ea6\u9700 -90~90\uff0c\u7ecf\u5ea6\u9700 -180~180", 0).show();
            return;
        }
    }
}
