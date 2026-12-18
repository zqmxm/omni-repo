package com.example.mockloc;
 class MainActivity$7$2 implements android.view.View$OnClickListener {
    final synthetic com.example.mockloc.MainActivity$7 this$1;

    MainActivity$7$2(com.example.mockloc.MainActivity$7 p1)
    {
        this.this$1 = p1;
        return;
    }

    public void onClick(android.view.View p12)
    {
        android.widget.EditText v12_17 = com.example.mockloc.MainActivity.access$1100(this.this$1.this$0).trim().split("[,\uff0c\\s]+");
        if (v12_17.length >= 2) {
            try {
                double v0_1 = Double.parseDouble(v12_17[0]);
                String v3_1 = Double.parseDouble(v12_17[1]);
            } catch (android.widget.EditText v12) {
                android.widget.Toast.makeText(this.this$1.this$0, "\u89e3\u6790\u5931\u8d25", 0).show();
                return;
            }
            if ((Math.abs(v0_1) <= 90.0) && (Math.abs(v3_1) > 90.0)) {
                String v9 = v0_1;
                v0_1 = v3_1;
                v3_1 = v9;
            }
            this.this$1.val$etLat.setText(com.example.mockloc.Coordinates.fmt(v0_1));
            this.this$1.val$etLng.setText(com.example.mockloc.Coordinates.fmt(v3_1));
            return;
        } else {
            android.widget.Toast.makeText(this.this$1.this$0, "\u526a\u8d34\u677f\u91cc\u6ca1\u6709\u5750\u6807", 0).show();
            return;
        }
    }
}
