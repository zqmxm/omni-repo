package com.example.mockloc;
 class MainActivity$7 implements android.content.DialogInterface$OnShowListener {
    final synthetic com.example.mockloc.MainActivity this$0;
    final synthetic android.app.AlertDialog val$dlg;
    final synthetic android.widget.EditText val$etLat;
    final synthetic android.widget.EditText val$etLng;

    MainActivity$7(com.example.mockloc.MainActivity p1, android.app.AlertDialog p2, android.widget.EditText p3, android.widget.EditText p4)
    {
        this.this$0 = p1;
        this.val$dlg = p2;
        this.val$etLat = p3;
        this.val$etLng = p4;
        return;
    }

    public void onShow(android.content.DialogInterface p2)
    {
        this.val$dlg.getButton(-1).setOnClickListener(new com.example.mockloc.MainActivity$7$1(this));
        this.val$dlg.getButton(-3).setOnClickListener(new com.example.mockloc.MainActivity$7$2(this));
        return;
    }
}
