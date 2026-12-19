'''Dreamscape Memory bot: Russian labels + automatic map detection by picture.

Place this file next to adb.exe, switch the game to English, open a mapped
stage, then run it with Python 3.12. Without --auto it only creates an annotated
preview. With --auto it recognises the scene and taps targets continuously.
If WoSTools has no coordinate for an item, the next manual touch teaches it.
'''

from __future__ import annotations
import argparse
import base64
import difflib
import json
import queue
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import zlib
from pathlib import Path
import cv2
import numpy as np
from rapidocr import RapidOCR
try:
    from rapidocr.utils.typings import LangRec, OCRVersion
except Exception:
    LangRec = OCRVersion = None
REFERENCE_WIDTH = 930
REFERENCE_HEIGHT = 2048
SCENE_RECT = (21, 224, 909, 1676)
TARGET_TEXT_RECT = (20, 1770, 910, 1885)
COOP_TARGET_TEXT_RECT = (20, 1665, 910, 1885)
STAGE_TEXT_RECT = (0, 55, 520, 210)
REFERENCE_SCENE_TOP_BORDER_Y = 220
MAP_DATA_B85 = 'c-\nri}TaPO{k{$e4g#BV0&@L$NnSPt;#>^O=fj_thn1{xBP)S);I;B#ob=h_HeDHraV?~e*GMOn=oqf97Gi@90v!zld84QwfS+U}efB\nf>iK5hHM*K@x<4~MVSm*tm##3zgY`UiZpsQ%lRWwm@-@6Y}6|Nrv1-\ntWKs_dmAfL)R_4=3!O*w8V$Qa4?^D^+S~{i}In(==1C4(x0C8-\n|3s`Vbw0H<{>N1H=E%^f8LZ2O}1>ZhpaXqZcn?X%kJ>JcpNU5eQ&<ciif6IHqApxKYHrdmzVxzJ}=D+x@A*5tmrjw>!bOs&L8S_i\nPxCVPS?lB{<PR$H?QWqynQIl-{%iyWxhLa)~6?Wd-qV8Ps@iDJ^g&#ZOt#<`$wAJ>Y*)`=4UN_a4|pFonL4~^+QoDYx8wSUtAAQ`\n{5m9sxj80e&}-Z&AXWg&6>tpHV;Mi)Bjoi@sBJ%FEAsB^;>^he-VlJIr6N2S|)ztr5gWvIBglk&1bkFgg<tZ*3*ohIrA`?PrRmj$\nh;1L<Uc&-J6@BLjC=KHW`Dj{>sikVn}%fmYx}m_@AXFgH~DO0tFDhnY@(uj$d+C4(9ynFpH9R3;=FsN?U#3?%-\nM>!#rhZe>#}|@T3kF-6*l(i)YE=%%)Ty`v|+HX&Fe0U%L)6g%*-xawypf4-\n<}2>5#8!xRWIA(A#d<GKCEaT7WqSg&vvKnnRZV1(3H!PPlm_+wLhMAhYM}C&J224*AFHBd^q&-VX-Wlha5-\nGFwk;fvz2BZ%hK#w+JGCHDLtex<H(n0G#ULp?RzuUtXrDNSM=DY{rW`DHAhozgkh$SzrzwN%yeifIbPYCKQLcC@79OQqTj#rk1F#\n{^F59Ic|Ux^5X*<EUAEOjM=y9;zrEpvFmLRPY^#TiKR#?1=k+@YprND793Xj%FTNXfz`0ee9`bHkk<{pme!YF~*Yv0&BayW^kH~y\n+y71xD)ypb3f~QZ10nadJP(^27UEsshnTA-KGZ&|2hX)Lo#d>F^>kjgk4(et7P}6$v*V`>-\nV2*bqBXgd$B|biwT|s|cWuzW;%V+P~dbfWZe&K7P&gk!<dq?vFC}i<a*2~hIm$XpF;ktR@Be(8o@D07vY${e>b8?sT<W3#jnUPny\nH2*)Oett1h$EB2$x-={PTchHO<8Z$4(VSIu_tYf#^XrbZ&Zs@f#hlGJ;t#|7+ZuP0k$FRERM?M)#~sGfnOT-}_Sbm9Wf-\n8+6}{Dr9(NRd$a6QV-L~}nivId?GFtPD$Cz8iTsx&v23n=}^=0#NkvoJo<TB46@|?dR4O~C7aLjLv_-O*~X1y;w9-\n}tq{=yo*zwC}Iu*%=F_SoQEX2zMD@znCgd4Q4`?WVh~;Jy7m40QWHp02p>%uSouq-eRl!QB4TJHaZ}Se3jwcp<BCsgdC1RZr)Q8E\nnOmztXP9^egGun|Rsu3s^ma8ToabnI2BOWpbLSnaRcrWa#wz<8Pl@IvgMKZ}s~ikSXchCtf%yS9_$`!$Mt`yvt?#PLC)Mgxf*4mO\nmWb5Uzn8k{1V`SxOD`qNwrNweh3C*1ah>bxSX0gt$PLPJ`yxFEL^fryH>qYdl&$*6tIjpG11()))vC-\ne1}7Zd8|^o=&VCBe6T37|Y*D+KL#XgGscEM#)Bw6R{R8-{|VHcIq(}?Pzpfrdn6W0(N&pQa>Qt=v)rw!s;<#3{P|CrJsxwx}TK@-\nR=Fm)ZQwQ5`UmKX}xC?+X>y-lFn!wsW+QF$<a;fM5wm0HfXh-)C>`Aa;QqT!<`wb`k{|B-c9l8o-\n1y4$$~9oMdWwSaO<d@Tj?pC9-\nYQ>C*KG3e)^2Ld0@tSgO<~X>3Mz9&eA{OlPOopNalEbJHo^zhhyX_83!m^8dn02h!Ogc4RrFIT8ekTa(C{M@lo=ejIbO&(cb*=<F\nGz$*<C6M@)+QyXm7_D#Kv+nz5qW<3@~H188^x}0yR4|^q0nFH6PV%(QjVXJ2-\nR3vTK$dyE&UZ+jd#AY+w#=hG!#649=LgT@E9jCe#1&vc4L%euD9vXXF~0`DA1ZKJ8BZVr_KvjSS0%24cRdX?Rc9e!tkP54-\naPmaFmUnq{5y+n@LA^Vvsnj693Xi~~;0^YCnz{LJQhUM=g&7}eTKGM-9a!e7n36Jy-BvLMsDq-VVLHa=97VQ(f>w)mI=O<DEORLj\n<QcZGIcC@@njvx0ry{qFhY@-kfE3$>WEv2<7XiX}%LmJwddR{Goe`Ow3asK{70zo_wXzg<J54PrkPztepBy1TG6%Z3~sM5)-\nZstWTO5=M#7;6WQt!Mw`&g&jWQQB@`RRK_eX>DR+<Z!~nfWq}$Og*-\nYE(D2LmXQTU<_2HGBmv(8ij|O)%dU07i?gt8J8K=TL%}5Hqr+jtYykb)1dKrc4cxjL8qw_nAHa6H0i1QuS?~Awf>6P6K^AnOXe7M\nu_bHBL^CzgL#E#aammyP}sBZJR<-\nt5k2b271`X`Df`+<AsCPW}7#wEM>HP)&P<)Q7(6*UwjuEEHz*(3ZgNGM}F|FIZ3(jaiA(e8(}p6UX7&nw&bbZ18a|W`^v!6*(<&L\n36nD>%|%3pkN20j!@>ysmC9iQJ5!4#8bO-IZ48J((G`Z`UBiq;}REe*edp$ct^$?$D0$ZGprKfs_GR9CFF$?9;Q47Tx<4VTTTwZZ\nb&y2wKrrp*ii*)^U<N){eIcqyq}{H#B%u!#^bKqPmjaz2BqoK!_x}v)o^k}1JhOek^Znw2w9)VTIOz&$yMi5&rRB&K_8O9J=2z*`\nT;%G7uSv1d+RB!VUr3!H{;#0|IGUOiQZUfy|x>+=_aQBp$+ZVG&*taU)<m{`qAp`7kWkj&YHO?i%{=Bq6i7G%m~7%!-\nsTWV&c}}kXeUQjK}QE`1uXYaWVNinw6S{z2S|?KdiTl4LdNnFsFtaok-\n5swKl9ZQPmZsH>*E^(qq1@m}KEZ(;%NFnuBv)l*+0r!d&vR^RhO7yd0s<z#a_t76&d8WAo#QROZ%U(f4}yjC9A1GuS`ljT0=w<oz\n(-\nG2f#@geRPsXKF`4k$$>U(BAP5luG;8R>9<Wi1cjwnE2FPdF%AJZzoQu2p>1e4LYmz(<hSO%CZzz^Yra}YlnRBPUCZ8T3h`YLOSqd\n765Y6j`}~?52t<gGp9Q03|W0+@RPSL+0M@Rt_9`Niq<0&;Aj*NH6=DPWCvgR^To*HBBnk0Mg?a^HZQxk13XE}9CphrXMBJ_7R(=)\nC8ax&*4&(i^Z9Xj=Tu;c<Xb~toRQDl_37!%?qx-;2fXd)XZpzadUZ~&eg{~?Vbe>FXIZh|4cFiJA-VA(a+{~*7}5I7PFrrg-\nX(HZPs8bT@p{-\nj^_+4m&7<Wv*OSqK13SwUSU`Go?4g&&XKpE1Tj?}rjx?K@aK>rL!!xD1PuFLOhvdtw<xKAGWR{8Z$C+`!md(n3ctj4?IK2$NXxSy\n_m0BTjRy;Ith5P6A@r6^o<dIR9IEO!Mw)klnC<KwO=nM0^oW0QtJT0?8UA8ptGCa}Ua}Ph;{H<AzT++VB-JxHICub&Gz!QbDJ6zV\n60r7~2)(K;wbLka9m4<S%ODG63jk|uol~7GhudEB5fGm*SHfo81pI^UQue3$%q2yS?`M7)Sw~MF!dWXDRPM$Zk>HI!$jL0nfvdmc\nSm+OfG8zq*5;x_b@@9S6A_KH%8MaN#I-5d%}Ldq3r!svwa!f|tv6I!0-\ncF~6(s}&~s5<6jqCc!IY1Agdbfl%#(o$y#(w<hKGtn5?&=IN<8{ZZ>ZF`8S`RId;B`e?FlyV=cTH$yOp@stxUvZ9S%sE(BJh3Io4\nN+^E+PAine*aIQBb2yNQJyw&8qQ`c>0$NGA^TZ2H4voo`wda950fKboSl}|xd*{QrpHEIp>4H0O)01_RymMmd9fe7TYW0D2Wd)oU\nhgC@t%baG;i7Bn7H^ils__x!OyUr>Su`v*hAOmpb|KyKuK)%|VkVdrtN$~07xa&Ejx`O%AwP7ZMV)qRNbaS1^pd<rXM*PQOd2|(l\nkLt?9y3Ezyw#&NYm_22}=w8kUx<hG$l7U*U9MxVm6fFgY=JC|8w~TWtfZRbO_R(JV8JSuX-Op4)B<~1sMmZWJI@X6RrxPjyG?7Ut\n_FaD#uuW^s!OR<QcsD&2e|J4yIDJCVZ)+Wq>MaCrM&Qkyo(t2+tl3-\n7A!r2l@!2q3;E<dJTh=bkwVYeajAPt2XLjh8e_o&VyA6rFBm@$Tu(MXz+1i1|UPOB4dDxSEzJm#C%&m&BILIBm3|MNi9ZJe;0A}>\n_ngqvdY%I}QnOh`B*epO@nRz@eHZQ{wmXEQajos4mKs>Cgt0~cB#*;J3)@aebUqA8MwgmsBA-\n?SZg)<^DZ#6~~Kvu@9F%~?wCc^v$89xMVVuYB@anxjC=OxdT{S&~ox{iz@7+n@0Mv;9s^V+~ft5(2L(GV#iOI!W8layVDCC!i~Fz\n(;_x#!s$z04&Aqf-%PJ?RDT5GZ$PR{K?ainduAb!5=5IS#J-\nHLJbZ2*$W=su(~_Ag_|LaV_JAF(PBv8Uz0!%r;~d(tbHV{4%^*d(>EgrEyCtNl!R45O~X?;g7$q&$6ux;I5&i?=QRaD+8Qs<MVWk\n2c#^i5zXF$C@DW#7GgKLBf{yYXjr_I-bb|#zQ(a)IPMOV2R_O%dgt?Gq4W|&ZxLCH-\ns9p0I~=IIS=D>xJ^qyTuexyLfF(D2@J_;6JP&_7xM#bd&eV|Y3*7on$;!q4#P$v6;LJVi%G><B()@4~e$_+Rg}qOsx!Lp79ie`T5\n=4+UD%q)UfozTOtm3yx+(wSyP^Rk4b8n}EZ4}6eX067d1mGk-\nR!h2kf+@4iBU!7XG6YMw^H9z}rD7r^uWCLdGNEFLuvcO&l)ywW)a~Q$khBQH0Z)!piBZLIrquS!GMt9T!hDfCU#)hi(!t1aQ>qC}\n$ytUSt-RAkHBOQ9<VaI-MyICfX|TT7t>S}^<7E;%H>uvU^S5X3>`L-x_>_Lm9=-9Y;+0}b-\nV=Myo&!^dU`nr?`3nWJ>lYkgNZal%-@m@B!%B$XnGYBLw4N-\n5X!*)BMh?L`Q0%ZfEw(4XFEVqx8*|B6u>8417dyf{FG~hEs5qiA1`0%HP#R>snAZc>88DnBgH5O_pNv^cD3Fe$LQ*~gE2pdo+mH8\ndfao^1ZN_Npl94@!ZNJ}f$&<OUVNFLtN&?DcWJDsiW^q6C*T7)3A@+w1(}K)X2w^k49gWY###L3hdV<Y~eS+4Q$_3dsh&UOq?Oo<\n??68(io9%A>HXOEWR~u{A7>gYLJQ%lU0L-\nE+VMQ80K*}wi7o_HE{Hg@J$*c;7&(0nVh;T0rU{5vdXyfRSDlay)FHXEXE5P*O20ZVcF0SN&Y%)PNnQipgi-\nTbnv*toGg+Z#w#US^EF-WH)TV(X;h9N~TkXvB+#hi1PqMD3p3W7RF(ShM6RMAEz9h@8s5@Jx8c@(f!2WJ##f-\nySu?`H(?+4du^qhmMXaDAf!A{(#HE2+X*bq=nhfc_=mF;q0yMv+g%xvdIe&jaUF63Pg^f<@~XbFyy8mM_^vmXe+fOHXwz?Fe{7rY\n9{2R^J6mbCS5LoN;iR0<|_qlgdKM>tu~`*yU1M$4*OAxyqRHJ6C7`FI9>lFJ|fs_|RvrDC8F+{Qu2NUMh@?BAeZnbIHa2l@7D>Wy\nh{Bs`T2DBf<{BV_eJ}g)?R5f~$OHEOkuHZ&Ic8KF{OQU=}!O0|P7zI?~!N%R8QJcUtfkyJ7tM?s!4)ScfSX58W%|^!Rz9WNGewmp\nym%r2I^H&&u8#>9;PRvm=P!Jr3~NQ+j&2#;?a=poF3K;4OJXq28c;FukV1v8ab5Qt+pX8d9`I(GX+Jvr^JwI#<iMzC?jKyF&J4O*\n~!&c{hTE4%ftPz<A4H6n;t8m$3l+Yu|>;aN2y|z}7j;tb}{@1wd$hE~tShfQ^>JNH=uu*sF;KPL0-\nOMnD$Y91dzMl}LjFy|HUEsVaVODQ&qW$I(8!adNpe=DAHKSK@_shrkH|V7~?YlG`olCp5JSLu`=<d0Ocr@v2k7N9x%pP&+fWJyPS\nd+Tbdu(&J6<87tUX<(R!FlHyJmEhjYHPkxM>@CSjF%xK+$Q*=T#Q$n0sZaI5nsotm7GbiF$#Z??XQg^pJA=F{K3;4KE*WlE4PwQm\n}iFg@|$8=c--pxPBXE%cWHRZa=@@?2-\nIc$xOwh+^eti^^B*^LU@x5li^=)+D$=#4{B0d&2>V=P9z%E^i+Uq;*;WZ4^(#CA11L!15XXzLsbW5FUyUn;kxSW(_Q&jo}rtS<|3\nHOyP7Qn+Nh&1l^to83)A$qGbjx7Vj9<IyrOy&@ESC6N6mvk|DgWxH^=`@AMgyUsmuLL#LZAw!lRkWiooBdr6Q^f?7x^OED#yKiQ%\n!5b`BWI>vrWkCT#0W^QvF^0i-\n;zx1#YI+7{`L;Wq0E{P}q(pUgg%J43D9+;8pZQ7TZUS@;1KMneJ;!hhP+gGG9zpXnz)Cu1+OSxNoP+!YyG>%^Q-\nN<q;p>j0>^pX`jO$5hg3==IT^zguwxe5#A#N7+$iHa0WO~Iu*ZI<4jJj^v%ge}zB9EnjQQlLf)b+6!v<n5Y8v)<H^ryGst-\nn}#=WuJW?zC_A{37F687m%6+~vLR|D8ur(~48I0N(Q6n_Y>Wv{~Cq6JxTMC|ei44YdngBu8t6Ut|U73Ku7sjvCHr0BlvH-\nY6U96R*}07A5dsH6}NhVBdUVaH2~}Nj^K2&HB*aGXiX}#6WC@)(uFB&5tdT;Ot0!Ry!PVpIlcNKMt;2g1tGJ#3XJ=)dB!V<8dc)a\nDK)kijKki*4`z>`Q8jgt2X%$5wr+4oWrkH-vE}I5PCQZ98RCx|86;~fn{&L&&+JJS|f$xE5~0WH#SJPbhoGZf$edJUj9ZxnK?YHc\nw&9f;?h9cK+!*T!~}=*N7V`XM0Li)o3;o4o<Evm=(2^Q<%6-\nzGQO*w8ArGW;1de2C*AjE`7AjNuH0M)sSAo)Q{5%tq@3vx1V}{{ixQ_6umxV(aJJc+d}J+@$em~Wsgc5YL95jZkqzRUStSM`n`kX\nreH?WbQxL_mZN?YBhi!BqYiSsWX?&8?cMd9-T<l1ZXc}1iP~{Y}hN(kk+-\n7zA=V!LcateF{WAb$Rjw}bljM<7zQhKqCFfTa7TyQaJ#_VGel(r@I9fVH9YS)^X(HaKK2C$C2BBRaNb1)2_uRDo{mK1cZI%lbFjY\n41FnE0ijYEy)b6)TYW+!#|tNW-PG*AoUu&uWS3$=IH`FO<!xJefl8z=Q0JBE3@vg-eWi8b&D?&9P=%luI3jkLk^q&ywjbTx>uG(+\nZ-Xl&eDtq|SlgvZ8wFyyk_lfDfW#0<yK_4==*U#KoT+<+dmgBymbEW3?nfjgb_gkDx>+$vPM#HX~dN$Z>>%OW5lQklGkqo9$Q|-\nfn6F*pl6wg?29$)Kc`nje#L8!qfSRIg2>g#W)?~iRI#nxu`c4eb+S3s!*U1%5jvmm$3Sme!Kn7#(7gx!8tabwTq2YRk!5!VE0N?z\naWGQ+40D2eCwGyYemL=O?!yTPh9}Op0++W>6Kn(1nruoum*hLE0Yg{mUkmbXU`QCU-\np|WdZm<<*cab?n~2%J)}Exv*T?e?#^E+~lxLM8G1~Vdl8D9@*k%c#M8~0C6+X)%QR(sWF%fV-\n@UZoOZ!Q_jZc=D2p*<Stz=5REc&9{~8m|c04pQyWP^cqNO;{Q=p#@37s|lr7z|Lb@U&D-iEPczAAtH|^<$_8-a(1J|np&HgIi*%-\n4O8g$F0eEH?bh$MI^Mr;ZYia$aGRL?ubTAqiDhTj->-V9!MjLj%-\nf=ms9S<p!Q#VKknE9aiFt1KybIjAG2L^Iq(!KqThRz5QtLIuB5=m16UKMfS?|T@EG%t1#io%{jTxnIB2MVCTj*eHQzeHJBUPijdz\nU89qtR~k5FOlKTFS}ubVgMs@3=sR5~tMs7EsIhL8<BWRfI`On6?Z&x!_i%r$s%n`F_w<5H8KcuE72^Gr9!uDEeTM(Akv$<iveyd1\na#f0a4DhWMp=X#a}Z<g2MKQrkCta9wZUbHsow{Z9qjtHIELc<e^8Xg>1xn_nut?K2YN@!L~MIVTUox$yYG$2~$RU_)$h4PFq>vy~\n5<vGXT@>G$e>}4P;7JV}A_DuP$dMSW=tK_36nu&y5)HqufD9=6z<dM9TXrXlP}|Xsq4gRZ$~##41AwavH_Y*X?uvU(So?HP;hX8C\n6JDLZQoE8)i=PECVPKqsWcSf!LvH<J}Vj$Ec*Epkzo{dryusBpt}AGnZDd^sFVNe#pH=R_ORLT!zKdiR&H+u~gA|bMd4twj{<JaJ\nSYP$4}{-jJ&{3dvH03n9Kx_UvkbD(UaB`38(`Aky)T_iOKP&N4Gwp%i`)wA@ec*btBmo?WCCjP(^GZ)t47e(iFh-\ncarEapI)v#qwCFM%o~t-U=R}V+Lk~M<*G>2{FI71SM2wOS&i1MIDNH~yi-*ZCah$b|Ir+XjGLnTN5;X9i#aM@zBBx-sC~-\nh`>}sN?fBVd2N`$UOcxQ0>)Ye0-=i9Vihjtu6o}J)VWC-67Epnms)=Z2OTYmM=GUasDHQuCscw~-\nVI8$mOH~_8jU`zYkEPumhRt=qKArtZ?^DI0f;)#Lx~gO`m@swxxZuXH*Z~XLQHOc_GQTMlUf<SUvETzyb2N8$W^+SP`+RER){?Mg\nWpkqm)^tiVa!P(&GCU5o)e|BLqL)tZEJfd}v{Z!mhSY+qdqQ2(!=z)tZf~bUy!*7$&y7>AwYdRL3pjKO<7o6f;&;R#)-\nsT}@D!X<d`$GWwxB-\ny<%Eq45j%=7dYu}L=4}kml6!`#L^`Jg!8Ud~$6;vXV7+4#g<!BiXfBy&u`ja<FuU+~90R_rG}2{2N<z8cHU5zvYc!KC7x}cxhFas\n7A=De*fijI73#0XDMt9QF<YCO6e%6Q^Perj^d&P1-\nUNFsxgGW>^TpFeBVS+4B`HyPT+?u$FOpJ4kH~YYn1anKJsdPEb^n~Ljix1lSc3fQZlstd!de6%6j@|ib{fKw9GjB!<VNYGz_KCwc\n+Dz#?S?-C?uIla6JA|se?G6EP&%Y3uF70I2Qee(mD>8uB?3Y!|QhEgiY`bNKP8pKY@YU#Kj#7VyTz3y?sIic-\n*c(+k4!5CPNj<tte!|=>q&8$j3b9=nW!g$5NJeZlo$Vg7lXBsT5=rGs(wdweqeAA4D!S`hQSi1XT&65sWjTg8#n}Oqg{+yc+^JAq\nlUJN2QbjtHt*rgSPek*)m(~v5vK8K6TZ(Snn}(ZP)Uo4BqIFETah|e3$$nw8i^9IkeLtFxi*-gWF45-H<n+K_-EDRoDZVdIe_Sxz\nj$;0)8K_tAO0o-\nEt<bb0@Lvf?mtz$(52WiF@>0wEp$xi;P@5BYKuGOr;vg!S&L|&OFq5u>h9XB;*0$_laSEY<ODm8z^Z9PGI1Crt#U*z{wjs|hRn2t\ndg02{rciJ$ua!n;Z6h~n$qRlIlB2hIz3aQW|M__s6b<ut(O4S>M(&fZy)t1VUrfU0!9$RbtURDTmt`HfCdtK1qn#XcM&-\n$sqd|$lu`!}X;Af%=Xg*f7(vI3*7&^PPWDHY|{D_f}Zx?^{;L0t@Vz&B1I3h0`!0!^)xp&dlk$s2Wzd<WJCYM%3xh0J1|s5-\nwDpHsF3nuig&1N_t-oqJ~Mx-b;JCZeuF`>8p>5h&1L-Be*{w={91o53ITn)?H5s~S@9#B@6keUkVM8&Ju9pJNw^-\nr(bjyCAC=7I3HEttvP?hFc9NwoU^M6pLN|$S`N*kQ%`RmyLolg?Fw-cdNmujq3NATBAViZwWBu4#cS)j9v-\nJCWa>l;v{1iE*{4OZT=Ul=~017G*nllKRwoovhaDK-&*>QN?WyR2|J-\n^e<hrfOD?!Q<C_soDM8GO7;n_1u!CN6W0}{XX0Q>Ul!OHyNY|puCI=R4g);<av|)<y*^15OV(!>vA6(vJpE`@|nCFH%qp+f=spBa\nSreFTl$um;D(eS24s@hWA(1FqDCr*g_Co@)&iE~3-\nwV<Dh>tMp;j4nT@NKAf`+*$EWVQ1q@pRE2k(vi`1AqHP?CQi<3v>}tNt6ZXsXZVxdh3n})J$KG9v3>7Y!Lb<T&r;u*<qlcJOtGRD\n{;1PC^q#wK>J0QdWnw>%4x{_8s>Irb^gK6IHgqGm90B+}{-\n;`APS+?cStBi33H;8xA{A1P((m<AY(8qQ0&;@Nkt$HCgkYSg7T+2t_2inmbPuRKfz_MnK8p?<#0r&<8l`mLG0UXurTtDUdw3ycWb\njjo`hy<J{X?3}7^&zMn5pkha6!r6ZK)v&N`S^a8Ij#1oG47=pBeHA@`^^dYxldS{_#3|XXLK&P^lSW8TUIOIAetz7fOxr9P)Atf~\n^8=IczS&@p@*Tvus^1G<1TDPi#D65~8X=>Zn%;GFRMa<gyzUDoIrmqLgIAIYIGy0He%SAs;LG*d=A?D%~ZrA>WUP7x4S*e&2szY)\n(G$j6N<Ai7UtkR_ubFvDa8J;IroJ@t^zk;&MH?l_v^?m2?Jnoku9=*pcKq=}2PRX_^Hs;8$^j;g{WUVO^IT-FphDm}1seuse{;4%\nq1R@ojC67pW&}351PByPV9Xf&<tRz?JIs=qcX@nzTS!$=yR2OHkszzpQOvoEBS#KiwU+pzdgDTFeYI7Nf+SJ-2u#*-\nBBhUsA1ZLt5=%8-&`;`l>WEqRF-zH$Kq>d><;3?oj3F7aeVl(u$DpOV&PE?ugggcFa<XXje|Jm0zA<MeG_lsgHxBp_uO!@Qg@jL>\nGxHB`PPINFcLf@KaCD_H$FbLx;v)%x-Aa=XEL6p}(Bw{PoC^mF@q1iT;*HUZTz3k5|qA7mm5lNHkJY?w1fMt&-\n*sxiKbW_6ae~3g@?1yg8wLa;N`?y^(1(c87pg`F|W@O69R1LVU(GsC_f-hfq2R#XcY#cpTm>vjWQ1vQ}lKD3j4rgd8+fk0g|fv?8\nw=TnUCaBhP`cmDKt?W7FGalRA)p8CL;@x^S{(s2~F`7<m<Ip=KaUn_Gr!Mq}f&l-&4ygnXn5CD-`w`Luo;Y-\nXiGNgXvWw8d!8SLr%g7c_L#@2gt0iXLU_>RkSzlyXA$aE#I|TpRU5==16>LQl3epp8=QX6cOU<^g01rK(S3NS>`D8%~$gdM7d?j=\nYRpy<1m;jr>yFpwmFjT{kbraqbW7B(d~SF(*Z3OczIKE~XSdY~Ocy7S;Q;RIG-AH&1_tSJWMQiGoxlmkN|~l7hMJw;qs3WY+*vMk\ny4+D%x@~l|m^|XBT#l;L<NDcI=pFSTb=LmCg|>g(@?n{*F1hkI2Dt3fLB=l?~+}n@V+@CtPDe9x4>|7oNBo0s2==dla-Mbhw7~-\nfFsv$1t_bQ=-<v>!Q~_r&keP-\n;%jYj^65l#=`5h_T^D_JwyI>i6#4GidijfGJbt}?xn{WM|&(%Tg%nw(tnw@M?NL6NebPY!t?v^FC@wTI3iVjnEz^|`&TB^PYd!c+\n5K&A|3_BDze)8sJv_Pk?+Ld1@A!Y6C2VQNs*FsATG&?u*jAR)R|LBVnuydjxU(|gJcN48m|aA!zz`mX<7kK(4Al^Y?gLUfDyV>0x\ngvOzvEl$33dxc)GWg7M>RfehD+$_Ea=2OyXSD2IW_3&}LDnY7qEXzj9R`;(;C9b>%eJJVInEkH?^_1CJnfAt@H{Dbv9g`jD0#$@`\nwIA<s^uWCvYd_lntI7~9Ja{^*Z{}@NoNL{74>h+rT503$hwc<wkEJx<qC781$k?&a0IKR?R$xy-\n7p!CyY*q<v1c{<kmZU@tmKyKh~8h%s8(r8w7cgZH>HYtnP5x522;au7W=u#NI@WtGkKEC_mvT>tPzx$Wg#YW9-\n78%2dvIQd{*RavKr-lJ6dKFBWdH@z)JqM8}>{PQoucH36;bwzUiEz@YdK2l|M-\n)s9Qa9)wVQx4`HiLXHv9?SKnyz=eUMfNZu2nB$qa{3+%c_a#JE&HkI+i>bM1wMet%*T!+G#>JAJMsuSZFhcJ@c4;0rdq2!-\naa=%hww(CG3xZhIG{%QpGqf{;_!T%Jh_ah|u0TKR98}E?i`;K~Rd^Pjf!e09~{Cn|_^6xTeHz9ml9T(*Kwi3kbPd7PIxh{y<(B+B\n1Ql~8^bA1;G7{UyBl*n3*a!$DbANyW%*5GYzZE$gS+WwdG;=n<}as^PW^l=*oMu&G~54Dw0!d@*zfynbgZ^h(Z>&*p7fRb|V=*H&\nzRb)gpMV}SYlw!YI9D7Tf)DaSZ>WC{<23}Kzwy_nO7_1JWt7Rk9P!U?4K*VGTU~aa8o1%`~ma7T+r;))z$$J>6sQPz6XX00_iEOE\n5>q-pT64~|KL)6K>>nNU=cN(Q$RwR0=5iX)C>l{#ZBBU)8HI@-^)zF-ZBI;y|Rt$}3$B}mDg+C_t*@Dsc$KB?z+xU*ZE%kYI?HA0\nqm+Pr_rP)+L-\nx1+et>NITSf%vaJD#owly#Whh9zo<AB*4}bqJZrtw9D${<MC4L?E?cn^nYe;`(YJ=o^9lOQ4h#1IBIFdF#)}s713|pdQxm9F(N~x\n+~TZR}4;3YYdAU>2AJXUV4eZw`dFu^aUY`5H&UXrp&0RAXfZ*;Bgh8Fl(g=q6?-{kw!@+3~Xx}&&bwE8}Gw>lM6}O*|=-\n(Qlw3ooC2ZZimSqzdyv<pMRON;ED^VDP005`npa$2PJJIWF)@EpR1{@Jd|1I`2pSKvxMCERCHdh@@F81T(hYOgp*uCz1mptzApa8\njkyG6a=|}0nAGXg_uy13%8);40EJ|vbf^jf!Vb7@?eG>U&#$P3_(~*L>ouvB7F7XIl>K_;n-\nahsQ0NR}in%86We$N4(9LU5JalWda3d!+BtY^1GE?dxQcc>JW8~(P;f3>hU4w0^jQ}UBYhTAAgx$hC-NH^lw>bAD`O3p6o`aQX{;\nc#Q|-\nmT6zbt|!X<bcy>PPC(fy&M5U=9N%}<%>i4u8HptWgNYa72dsTea9=6OxSjq*1Jg6Y&mqeqF(iVxXT{ese|X%_H@IGQ2Ys%o)lJ6e\ncbTWDvoqY4^=gAnAium1UR>GU16--M1g9KHqJ;Ncn`~YlibTAwQNIl!<@RzAB?I3C~Q<1Z{L*Aqq5l1#Tze0s&|l`gV(0d>i+uj+\nbkfTiE~BDiNi-\nJ^z7<8<i_;fA0Moi<|;Tx#z&mmFozM<mEYG>o9Oo1ju<IipnLj6B@GBLF#oLn;T=12lZTUQSX~Ri)?#t<2X3uhX&;V&$ABLLso;!\nxW6L(E<<;o*g5cWd@Z5+Gx8WjW0$?|Ufhf3B$3fU<R~0y7E9KT1YtoqBtpG$^K{VKO8;Q|Up~P@lct5itJG7|T&xCF+Y(ZvaAql{\n2s50fUAc8I<i7eprDhQL|NP;(mi|iMTYgb_#43>}$asmA5LAsY`rSt2|r<dO0{f%=6xb}AUjaE{CAC!%N{SU9wXw_oB18p=_0@Nh\nt%%Wg83SDt2@ED(8a#?iF4Lzb}h2SkFfO*r7T~y=ha|3noTB&$`hGu%55S)#J_XM(NX&KQ7@^yC+Z@w!WC$w`wDU3~CCfq8G_6Mn\n!c@q5EH%9qTPj4wXW{`h@Ug4dD-\n(AUZhQ^H?H$SmMwUTD)&>@e1mliX^ndRZ{l;vm%l+?5u{?ego3bjM&f=XeK9TUz7>|+#sk(J4ERG(M!153))AoM`_gvya}<;+CJK\n??1WmB3>m#{r<rzPBw(I3#11V^s&}dggtmCWVda8A#RInPd5mpfMeET*|-\ncAUSh%gIa3Wl#>GPYh0+@fb5POzA|#cEELcgZi7Gr1vBThT69Dm`h)90#0HS<Vk?i*d*!YN`T8Ek#1)Oth6<-\n2t~piH@39LXyhzU2u_U55@eij;9o-uoZH70)5*2iU6pSYqo|92GEase<oW2ZDNkQQ)PjUf9g4X(KH8EULy9)MdNQ_yX-\nc!PxlA48Z%J5Rs(*v|yh||Wgs1iNIl1r#0G_3U~6bLlEj<W3ntDmon8xtOfmeYXKx%JVTB9^%-\nCbUh{lIp?&h+7}t8tdD5@>V@2^)}tm?b6@7gJnM{*^D;t$lOZqGdrS4VjtL7p|s+oMQt*Vo=A)}t<(A}(D5d>*F0;HAG~WB7_Y4d\nWUEm{du&d}e+tjTcwDoG!lA$CJe$;8zaah|3N-\nn)_E_x>k?Hfgu9HBq+Rv=?+vw~VNjHFzi(2UIol=lHjy~PhFI0ZnpNV}yt4h7(ja0tM!u)Uk=i-\n0kpUUCbY=+ZzHymsi3S)CH`h5FloJO;jv@D#qF{TBexus4l!L%_(E&C~qy&>xs5OVfCc0dicDD*VHhcB@=Pep&8MSohK+4KZ<gV>\nkwE7F`ZXH+n%LZ_CD)g&z`G$~V#dQsafPxYRu0N0@o>ALq!-\ncT&Nsx0x+VY}<4mkH4n*Nl30J!z=nV2$2yOun?<ze>Lr>VJnHbSe);S)YbdEoJ9B&kzm;`JIlLm&|gTMP3MQ#&{XV;mM>Si-P_z)\nV`L+A!Db3(seDTdP06CWA37M7x}Ax^EwC?r=|P^a%!sWjB!}H)>*;6vkW;2HC2;lWsKVI2-\nZXJt1@UT(>*YVJ8B<8Oi{?@wGjdzIZJX=Tz-rgi9i^HWL=a9D^L`SbdV-zGA>P?lamP+BeVJ!?q&|qm@)CeY86ruyVfRHq@y|Kc6\n;N!pT*y59j$Sk3?mw=ngC5rs|krIFM<y2B*8yjxnH_@$qM;DfU8c|eJ?th0XbD=VbyR8j2bm}sRIlXm6_+{gfg%3`WLqfB^6YF#)\n?Ul%t2whWKuS?KxHqdoXigv&g~(dtB$HVO70A^UYt2}!2HKKCyOnVpBpfi(m*oIMCCLpN}RzhaV*2;$S`}L5Nfj#{cj0Mv;wFzaa\nN*JM+eGw03G_9Mu_2At$i@dE<E3~cRw$Fj3!FZdSRC}5@ry_wns@EeY3CdZD=*mzItKsXumQ+*B5(PN7ETy$ReinNCFsYK>Dwud}\n?5+k@zcQdGDy)`z>{TC}GPX;Uw)f+7IF0^&Q<b?rzbCc*OfJaZ%T7VnQ4q=<&f(1sx7-\nV*@Tz3))Di_Rn$VAgz<`REVTDQr0_G&8x9Xr>L=M)k$><(drZjf0GLvE4?L`Om%de8@xb{?pXfuW*M(axNj2ek?eUhrNpWNQJ<NU\nijv+yQ$wD{K)F4Z&}+SR!9f?$jq*(uZ2FlsnOXpstd7(?-\neXf|p_ilIYl1RQ4dUkFk3AOKSHzzMmMu20&&Cq=lASsrymGjv8X?<qs_|u@+_yF42kE=&vm%>5DVc~*H<Hi{BrkdYBy`g^S^3BbG\nd>{G%McOjhC4P+QAO8~-\n4D8^*dzV!I(f%8=p^rXN;S5!kiX~uEypd|!6i$kx=sZdzsMM%#$+xm^(??(6}maL5@dEwHpx&$?3uG8zPk#QzOJO@x%M&$HC0eb1\n8&BXQHhs@#M{e~JQ_lWm0>=CC}<I;hIMb=eG!8YWH#^{Eyj(TH&T&q7Gm7U-e<U4rD=w`ispm_mvqG0Ub#6u3}_-\nEVgvem=G+(4A`y45>YB);P=v&*!xRGbqREKJ2yUt^Tx~!~)KRI3Sh8nJ872wQx1ji4kIauHh_xv}dKtMunfyWx4V1}>BXH(DcAAK\n*rV_<E^f6BI+8Bh2YG^ug8NUvcx%c|Nv%q1|yQt@HEWJ_Jr(n2&sPx#K)Dp9}M?k4LVk7P-\nY5jGBNBkcDSp1IuQL4U22lIayN6BSo6l<UkDpioAU6I2`V7y#KH;6trr!-\no_(G7FtNkX?K$YZIa5=66%!koB7sbk73p_{gw+c<TA%yR2nDfw^c{p7G`ythxULfPBdtep=A0NP4kXcyP^8$T{<C?SY)sW42iq6&\nN4ZN|k3YP4FS?l(=;XSOt_0|h<mbV3t_<`w(XVgH~U)Xjys!qzXZm||PHNF4_vu`|oNu&rPjjaz2yr*hexxe5fT+oAVR%dY+j{b#\n$HJnl^T6QB8vZ9v#uNA7$_3A>`U<Y3mDr__FqU`wtlk}?~s$b;TRW_&BeJoqr$?Y~hm9^!#NV?2~`MMEsS{B5_l2YF3!(^|KKEhu\nqLVKxZ&Y}P{J9VJ@sKoM~@Ed&nUQmz`Rn@9bCz;;gkjVtK^>o%zrLr!!|Q+K$&OD$GjwI{LQIJK9S<NTw44NqN7E0_x&HTum|3%o\ncy9IFkjyB;L=P2k<Dwu#A(2`4mqbMuau)lVmy!&tmpqQ2z7cXLzo$7vG5C4&--\n!0z$}PWS_B8wPu2^3VCDKi#pEc6i$ORMjD|f{kQ8U1giLAV-UwT&VHVNAs4IoHPzcsy)5d?&3+Ruof(@9AyXkub2Lfug>4`2aA7|\n5A=ofW~6M4-\nP1R27fo%paA2<reJ2rIqXT(h=|lR=Wn%7`M#G7Wkyz4SHf@L|B8ZX=#F}>kL4*G4=H3V@Z>x^r3Z<~S=;GTFlq3yD;P?BTSxaLVF\nKqMq2Iajp_DuChC{`4>tO|}`i)?ID^BU#6guf}(m#>FGOys<D^%9%?+Pvy|_IC$y)>H~Cl%rCBE(IWbPCe3BoX02$V^vF>RIEm#T\nturnAY(#EP)%<|JxM;I?5rv0Qt&nNw7;^IjA9$JOdQrXs=Bb@UW&Zupov64-Z)5GIl(Cg+~(=x-\nV*KRIUhg`OH@Dg8h8^}&K^5N9GQec2^uU=q`afQL?Ot2;G&)!bfi@0Vm}0!PSQy=%9%4yu+yMMr<2sn+i>73m{JCam1kVdVw_eE(\nAT)tS3a;W)I@Y+S@;isq3<nbE^WBT#`TCt^9$lV;ueF~w}o+>&u8c<asgc()V+|S((2-\nsq5uR<I`C0K?sD3#59VZAkTZ<c%+Wmp1yS?|RNr>M{|Yh<mDA?RE+Q&XN-\n=?q7Wg~@OB%OvyReizIV?Dv`LYEnj6);bSSjS7Z<HmxiW$I`XP&vlz@GDflmdjw!e!AeEkJv&Bi{<!{To{i9ZIvQt)fRU{cN*6+0\nv*Ak_+#{u<Z{Ei{~QK1f4@HQD{gg=GRiAv(@;c2eKby_w0z%ZD63Re^MyE+mH5C*8a>G<)6nxk2Ft>z{^QLU-\nW(MhaVlfKAPN!M~`=e5$-kW7Q6Ara3;YbBwnpftJwm~SurYYO-$K4(5dwa2B7LaV-\n@iNfTBkrseOQ`)5WZ#yGpTwE8*OdgN(;(M8rcMirohE_=XTO_w`G31&*N-*9(W-\nt{6se^arPP>NE>;9u}=(pBX(XI8IYXpFOl#&Viv4;7;s&qUQ^A!*$J~3*x8rv!)g?0KC0U)hf>|Zz${Nu+WR|gq7MMb3}`7#kBU=\n<r`~JT1X?M4;I?>qIO3S$@0dA^rY{>GLMdx)VilMYxelDp#I<(3XTLHWBtYkwBIf9c|kftFrBaaVT;B8gZanepZOn&_^Rzv4Kps_\nrlCGtATwcDyr*>}4ng!T#@%eAIb<EzR87s4j24s9QVfM$YPw>L!T)xBdXnPkiW+}0_si~Ezc>z59ll+hIhI1Oh>~JBt6~fh$#U=$\nc8uL|h0HnN3Itv+f*4N;&;a55+Yx~y_+E?vYQc7#1lGdTe^o%n$mj|(pv$D;S>%LVk+#RXjhT~cXq5vqZr%ptu;0FNd2oZSXr+)c\n>c(6JjUeNI^07Y{Z|@*Yn9<;?;EHCWBj{$1cjsUN5=NRszY!uzG6NfF(`IoZgnh`sk5g-\nl&)B6kI#SjA@pd;z(Jgs8TwCmII4Zj?T^+b987I^d0y3pw*cXhVgEq9Nh%d6R5!MPo9b44=r|VA2EHac47lJ>zF#4SEJ~dgLW$i4\nq%@yQ5#<?IwQfo_jzX@Q!MIV5|kuFY<Jb0Qc@!DAe(f-\n9WIcOj`CXpX~=2SeT)v7XSI+BFO8;Zki1ZHLBi4sCi6V%!(V6a++0LEuUEyC4eGqZ93FHU}G-A;UM^;NIV9J$6w?oP5d#5n>-\n{%Yy!nN7*s&F+TORlV1g8hvPKoGgQ7f?VIO=l;$7+1KM50i?gPA1wYqd@w%wn@oH4!O3s@r4Gd`!mY8FR+8i@)wX=gi0jPp>9%%F\n-6gm}X9c`B;Qm5p4I-\n?~DbmcaON)x6j(Hs&G7>nk4Jd15`fA2uxm%^`2<S!UQX7_7Q9!367ur@$U4&^2MKY^Kh|CV0lxU52%abI_#oWgjikyutLqOx3#~e\n}=_9(e`<Q^bYcGAtsQ^E}ggRjCNwqV93*R)GiLA6Nw32Cvr$_o63eyI}-=1xWvO+-\nUfeu0i)6uaf>601RnO#MS@xsEnwd%aP}?@w20)QPSpIE`&6q#$%ExAE|ykQxkjIU_|;_IKcL3dGU29M5@MpEfY=BtS*wK8;U`o_*\nTY+;}nAu?9^Vg+StdlNs?M3js;cZ?Z=J#HQr0LLej&<7H&Mw4Lq?N&QZ0skA!|M<KeS@DjL)H5(fZ1tZ0Bx^^l=O|m2`Z0>nFh(i\nP!X4nN`l9q))p%k6UAQ&T=KdZ3Liy+1|Q5|!-MD~UmLkn&Yp))?Q>^X^2+ny^|>3CyS$}wmR-xp82=j%yo!d7O73F?);B6`Jxi)k\n4ZM1b@cXJ$~6hwsa{&eq|`bZ4ay%ZKw}IsMD9vzmX3IspY7kbJHRdRq%WXr(1<tDmQyV^(OCXBce|<%Maz_Ag9<di>~ZahU_FxR)\nj_)9A&cHwF@t2Z|yn;Dujq+m+21Tt_dpS79&-OZy~G)&L~iF)S#J_8X3Cd-\nl4XNMT_j7#7z%>uoY=8>k8k=jPdZX`4%OnjB=@`*7SI52SomKJk^^5WgczrYGNMAISGgcqyny^8tdgX<v_F57N=3ewnqG1Tf_`gM\nv({3j49*C8QBlUWM~e0vchTf+=dyQ(TWP_E;)cB^o%r?~;PLV>3?o*9)*xE&^qb3a9^`Z+1ot#s`(#kX#9q*p^y%+#;X)qp?B18j\nJ9V!WR11;t%+jGTVNUX2%UmY>QggtWamN$_2QkJ|!oLCCX}4lC`2G$HigXM+Ubeu5Upa%$ZNrTg))ac_}V*Z>1Nvv&+ntWbU3y==\n(i*gD6tTJw?5<&0;a&$yQakdJ-fL3j4SF;kxBJy+#k|E-\n>I$xB)wUo$YJSrWz~&E<Q(O<>b0+ceQ+OG<nhgLQ$jZ?#zE7H4IX95!qyf#2|MOI5KCFQIRsG+t|GG)g&u0e@QJ1Wp`hDQqlg2i>\n@gjC`4Pns{_i?%^0|Ow=$@RZ~z$<u2&xp3-\np|qumq)sP?b<h5lJuQ*bNs~cTsIghW;4@HNy}3OAj&z_|Cx6RG#FPt4+i<vRE}TbWl~#wI;Tcc8zET8KR29tU>#4`Hb1haw?o5Pl\nH*>%z?5!?Y>#ETWTX7ph9Rh$WBH&>Adf^&%NujZbY^!(SCi@6&th)#$GR4Z62AS8}qjkYB=LCqC+|%i(sU4FK*jQBd3n@p(%y(uu\n@vn+q@KIhiWPSfd%eUNiEraG&-\na_FQjl63WT0{d5k)d`33%6^G0?HjBezfIl+buIgd>ML9skt@d+brikgQm>8ci1DwVdN(KqReWoP54ij4@d_qaWQ<=9Ai1*fCa?Y{\n{M)x!D|{EG#dIi77{C~?aOh~BL~3YIGXTZH;O^DDbjI=K}8IDG&3w_fxr1u{7l&og%H?-\n^OR=x)^{bs<M@*m>3AK_r<HGkEEfM8z!Z$WjxvMCKnGO8jO8!<iVvNLqZdOsu{YkV67{Ewy&49*;fV=iaAq(RSVSaWPsVZX27HkB\ng~?qw-Ao7RhrJIHos7RKs~^G4o9pFfIjVf!c^L@qXzet2Df-+&S-<TXp$@oEf91#)Gz3<H$sFGe|#GwVmaGCMu!4Mnx~Zt?X7-\nzBbw}y&rH&B$IaL9h&P`FQrxeWdyqy)fVYT2ZNK}-\n0|l$VNOS#mRMz#Z6jsXR(1U{g`3=+ZEE@4jvK3ZpfTY>KlP{6?)=sI1^<A5F8+=GsVq{*(2LGeneZot{SClY+DMNoi6oY2=GqE}k\n%}dDD^LjuTt37bqvDh7&@2nMqHy=OE2*1y#IG%}#hS}nA-\n>26Ybb5iR&iehiqN2vIfyZ$zgAON`d;5Dn^{9UbOhs{94<Y2U@`8ND!es=Z_Y>}sadu0M=Bm}=~Dp6wmmHd+d)*=0P6~q+75^7#i\n9CP7WZp56pTroW$0oy?zc?F6pEbli3D3!q6NZ=qe|ALvldYa3%aQ}{icJNW*R^_MYYg10(-WoS{Fk%#J5F1fqW&-\n*tBG~5P?<@X{25mV27<nhH(LAVChw?IyU6gGY*~O7<aX^=2b_P{I&G@GM*Z-WG^;CBx`J}0;F4A83iJZ-IoKI1jCP9M?w6RV3<Oo\nG<|V>dt`6&BBjT5>qx)Y)3hL{ra+RlldxkDr!=czbl$?2q-\n8|W0rV|VY>TDNVb2k3ajmUpvmkBekoYbOXGEJ9WX!?pJnxMZ&36~xN;OS`?P6_7leXj(XslXYIRe07AsDtZ<vSb$Z~<=MO4{~mR;\ne8PWyZ#3<k$58b%4iY3|SIn%~4MBh&QZ4=(9)Qz7UsPmte&z86QuFSTFJIyrUp$X|sBY9df@{*Nop><Jdx&MLP<qsGFi6U&KE-\nA{7a{O{$=XdsX<{08p$S9EWuh#i|;KtyFD9^XTlK$rtO_jiwYH3c(0sF<Q|DuT@kaN&zCmL9FIzDCa0p#i!tu5EPrE-sWoi#)1lC\nK?<U;C6yj@NXz2}sC3K@c2Xs#ivC2Ximd<c`8Yr2=K9Z&3<ps504C&bzi_H!l~6+rxL{-\n(O|5<^#2LOenNLq_Gc6;LiaY)8QOa;XM&r^FviH7^nYx8vKTEOo<OWhIyW8t9`DiOo3@j9mv!GLID5DA0@rF2^Ld8h`Xoq_NCRSK\nw5aPik&JwNmRwltUn<xgkp;f_|5*BKN9X<S7&aGJxhYok97m&;BM=q#TLCj0ckA7ASM;U;L$;IHnU{CuBX{|_JsjZV1B?f+-\nip_}k#;KUf1|)SRUK)MHtHU8ut-1SQax=KK)+bDI-\n6xOWk7>lP>DLEBd91fP_;mk^J|L8bd{DafbKXB|kqIamVh}iJEgCpTp`>=jGVqfMm6Y?Vh?BJ;b8l6+mL?_og;AW9>o~s&+>Mxcq\n^*KcmgCD#N;4=<nzQ?$@PIkmZdAer%r5A{qB@KNxoQzE?<T_eH4*`ZwD65E8#UMZ)J#C6d>P|C<{6ljf`~rh{u(sZi&``ryS&06I\nhsGh|COl!%qpoo+4Kuk&I`#e`BOOyR52%Wp+>pvq;5oG05f!Ab3{);`)~_?$f%kVuETRb_>LBttqoNW!7eAfN6oCQ&H>5E81J~fj\n)z2KXcf~I68?5&p2Sm?!I{gL(e|>~T#cS_;f*or$pwUVP=3so@iZWkEv0Lqbu8F1G|nDs+a>B=B9+y0ElXIp35VItx(wY0;@-\n^(A>uxFNrQGJG|gEiU!Cdrv2DmJ9#fa7=O~F2x~@H9aQY-3+pPTmf5Uw&svknxw0fr_T+`GX$s)-\n#kWI8N>Q)~TNyI(rS&brWn`>0>P!+xuP^*Am_2ABni~jsMr`9W6p>ZX|tt;_w3-M=J2w)hlZ@a_#wEMc*UDn%v|8=|m{xv5Wc==-\nSJN{zvUw^;;zR3TZx|mvq4i{)LnU@i`oQ}z=wxo<U%ty@9gnBN0S1)rA<RCrAnPRipz^_%3Z{=RLh(+WDVasyQTu50tTzzGu_|*w\nhRimF&p+a?3TwXcCJE?#qE<a$3OVwcuCHKTC(sltby#r*vV={Sv)6lJ%ftn;{7$`Eyq~}Z-\na1ugGf~5;EQ%VT|*6bt!h>*79!{cP9y{@Cg@Tx)xhOv1^j{dB0kxRhrEF2>gtd;l_!zs-\n3ajyysC1d$ipsZ%H?@}P=X1Vr@L%(_5uQ$D`AE+z*%yJ5vYl(;pr9Xhh)z!eRXOfon$nzTAvZ&ot7lgt97w>Y`9>=PVlFwE!^ITY\nA3x28OF>?*FJa<4#{bvybtfxCs5j;=|Y;`pzXwa#3S2v<T=SWuBaHyQN)#Av2zz)|i^0MZef9E1sA`=8dJ+7cO!b-\n=DHXJe4>DXTuVxhWr&X(VZf9%M>qlOt1Y(+18*huRPrDIX9WPObBc&sa-QywaW;v=$+FcgJ?GqfEuv0uKhru;*VEu7>@*1iwRj}f\nj%Q2iAO`OhHTv_$`=rGGIw{#7gF$L09}A^zyC{hwMRfBH{#Q2xbkBY;ST!=J9`z4R5Cf7sU<(V@667Jr~G*uKuReQhgzGRA01d_d\nXQM6OVS)wzpu>EuUumL~;-Fef$*3p7$~nQ`N>-`cjL4U&vf8Yt#pR-v#)vX>foT2)BNa-oIJz*F+LB4bL5M|G~9fPy8yt4FPtN{}\n_=ZP-r<ae}Vlc{>}P=rO?DS9632^ja0jw{sg=+OJV6K_ur5g;0Vvxg|<UC^8n(i4%+teT4Bo0-ii0lu?65u#;+36-\nHwA4`bi0N@d#<{Rut2kPq1oCCY9g|Fac3D~jS&3_W-ot_ZGT7rbyKF2^oxHKnek0Zh1USp+&VWE`XpG$k03D}mv7PR<jy6)?n+Qx\nUUF8>FGlq!<Coy<lBQOO4tXDkhV3^D8aw-s~z)Qd91_iuw-\nK#1uygTGzhplW6k`DRH`7_q*fSQ@v!`*p?QzAV)M#VpdrO!_=X*l`U;+<O6`*R03?e7l)i@d!}1reTp!B&v3$nkO7V}+ik%Xos3p\nCEWU`b>i%%@xO6S-s2c;96p9?R<ia8fcLwOg*lUgyh=x>$$-BWn=g%$k5EJ%;q_1N#zu8JiPIhZ=t-\ntsGT__eTON!bGQokLyGpBm_iUJ3~fp4Ym%WNAemoFabm;sf-ASn69k)~TJtQgP@%+QOu<2hv8RIbOhI_D~iuGa$P_YfZ-UWjBXk0\nas077^`#86I5bEF<hs!$|2Mq@BS}Z#dMTA_PnUY3{8is7;rK1{T%r8V9U|`LD|3qll^iP_Nj9ZhpmdUUVad1gScqMFNU5S1%5~>v\n^=Jb~-j`7u56I``igNoqpYox1?YeAAF&rY2QliOF(z}<K7fyo|A&KL-<Xms<-\nw%gSmlcx$EsN2`OT}WA0Nd@IP?Pqft$X26xAwuItkd<y?Q~{?i|EYe(-\nz#SgSYU0YGA2g%6RDRey)^%Q}vhwc2hzxEQd<x&h)6ZI-Qw1Az$PP5f=wm>PD-lCRU)>xNKzQiG>AfD82v_q{$G3xD^5jc^Vs!!`\njK`eq4g?r`<n_(+e!8w&>H1bAi6y=JBS`_7?;A7O!vq0e$L1)8sD_OT>B-\nawRUPvcY>g`ig@%xy)kFba!Imx>bdtZwZA1dr`<13?q%}fb5e03V0Imbpup)^j4s;nq>no<6;iPEf0`qv1}+s{T%zFXG8hAsjdo;\nU8IHB=u!5>Uszb*P9Rlpx4&bC{bjrv)0TatZqBZN1yF+p=P2K(KFbF2fOwe;v$z;!~t&3>SVQK$HSgRrG>6XdJB`z_&c}1x8&gGv\n+Zl4#q~YSxusN0iG5~-\n0Ra*Z;82qn5ET&Kjs4EC9O1Nu4_)fF4l+sO;#0@J=9=U+KnzY*9}k(T=7=o#&Ta?t|wjzwxX%;l5{U!Tv22xt#e8=P|d;)rVX037\n97PlpYH{aT+?zhA-S>oUKo2#ontB6z~TCr^-\n2810!+`0Tjjs3@QA8rhm10P4h6uh??jK7D^5Tv$V0XpA%E8ong6^1Ger{;p65_vV;W@K9QE<doH(|R?h3?}rC?TH`@=#&6ht{ua!\nGvLEC^giB{(WMSNugCI*L3vELyM{W_2oBuwaSw%y3}d^#;FlKKwS_{EZn!!U5Pf`mE}Q-\nmRI`yvpA{Cbcq79F`#NQv*{2(p&20i0npDa`Gyh9;k0m_@M=~hg~pge~_d`>cnL?;?yXUOY2=Me{qaPIF7d^7F&<<#&UmPoS`gTj\nk`y!*?TqBXwpt+uA96vg7iY%HRVv9W)#RxST$6PmBvnTyfWzynnDaYtxJh1BsL~rUeWrwG*Y1ZiQ~dAT-1|O>c;{C4?mm<2?iT-A\nBoNq=sES66z8~Q(O9@-\nqfKtTgqY$zIB`6v@!lS1C^B_U=(ewqUt$|ERtSFx&TL^nyN{`b(uDog=B0nfEvj#CPQ?~UX5@WJk=DlX*xYqLIzyZWxRyYv12C-\n^){IP!Rqq*n6a-=#-5hqDk<N~fK39?H^~6Tj{HZuOH&LX-\nihM|^W?4SN)+Sie`_9@q-Bco<wJ(y#Sa1#L_4&-rKdW!Ei+t<k@;Wecib<cG9{%&c$bWe6xn-ZOYnG)1)B^-\nC6HQjFFVP&R;W0ZW1e`)5q|8+zWkVz+1R7?R{KK%h8quB|5eYHBXNoC*1)8pmdpMm2nuo0oYyopB#N%~+Z^<X5v{F~-\nicI5Ptl$>{8*0H_1-\nLpZsg@)~KQE5Eej~*0IT9$f^3~1Tx^|ff(TU3s<>Yi0Qm?i#D=i?^iYPRstZ{3m`o`%9N=N~B)kM8*DMnGF9uH18k|5O3v?VVOVM\ni5DEdWrh#l5m9G9gaOg|E~mpePGh!NsmP(ezAv%y%v(zmL`hH2M;pMMxDHA)jihGSptSTsFF2KYpjp`NE-\n)4()uKpei%N3RV)BjWA~563NA_44m(Z@{bf=t`(lFL+&wSu?2K)4H#eB+_Ky|r`jwS(T1)#`*_@~4}(|SoB?>QGY;xHOY!cxxeYm\n_oudxf^hXIAAPs6Bn=Ah_LrHBW>9zCAaNTcRPAR8wGWp)(Y`T6j!gg541(oO!gw6tmVjF1yM@0BTQHwAnvJ}=C$NFK0QkIr5Psg9\np45yQRUX~4{1e<Nfqqn`h+7@6-Y3}nbjSxBnp}0xd`-#f!xzPZqN-Ep-OM-k(@xzvQT-\nT;4HoZ2DQ}e=Q?eB1RCMqer!3YnyKP^<BKiQo(#^p0WQv>uhSgH}}M+WHbQ#Yd2Fr*RStx?QD875_?i%rzPLU6Q|+i0|D`Q09JFj\n6%v=^K-\nl8*dm*1j0Yk3m#IHTinQvWsXrJzgo}{ZJ0MEaQ2KE9?5hk#qTDSRAyI)Wvi7xJz1L<3a2+Um*gBqOQzK8_PY7GSiq0Ej(_9~f9>{\n}U&u%Znm|X}M~V4P?5ChDC{HV(u#vu5d^1fihGhh?Tp%&M2hRJ{^0cFJ30w7O$Ddp$n_C|(Qe=DRlQhsa%Zhn(W-\n=qk%QPOaH#0RobmGiP>kVi5Z{JQ)C$n4Q*4snlyFdn%o=B)cj=E7z@80ubc8}S$yYsG0G_IZ4fYHj^jA25+ztwSjdsQSFlcMPwZ6\n393^ZSUF)4Z4JTj)Xm>i$z@Dpg*xK}V|)dDn9Cu;vtoL*5k)8fG=zq4v?!u{G#K#04(969GtsJCV9l!3E>~w-\n@$<Do4g|T+_D$>O)$zr7FcFR6dZg9<xTWn8SK+3lYc@Y><4bgG^>dWQFj_YE>^|%x|j6YnW8WCmtySmQkXPbCm)(F^1?0%@&YpwP\n~)L_!EiCyBXyoi;5TlYr(WcWt{{eafH!Nr|a(GDpSbg<Hoy{%R6p&=OgtjkqQqZff~ROBp)5ipmBB4@rprsoF7JQDPd63-\n8(T3B2x_7hY2(?=PZ-\nz6wJIrmU%M3zfj#$4ff`kXPZp;61nIyAh|IveVJ2*PgT1FC$UlI<k#?L!(}*azHj#8SSmgyv*D;X%@%1E<ZqMnjx6Bde47Tz(jX^\nF9!5?1On7m_FW;ZdL1kqB%4y3Q97t8|8EtA*=1`8TQ?;ips=ds3GtJRm1HLG9L9RU+oWrJ-\n+ESgpBo6x)WKWWHJZ)ZV5|BA!s#4I0wjzjmwh4V$$63a*6clV5u<5KoD7s>O)&L=+<6IJ5Fj=EHat;DOs?dWLuTYK~_9<1qHKX#N\n3Yp1Pl9}&ocKfOSUPo_ee4VQAqGtR{ii_0Ri!&Nqq2M`l;3SL0^QTA<$&1LLM@5X>TiDU1Sp0JgTuQxV^Xa!)hPBC;h9>Cj+h6!j\nO?0Nxu$GYE!SV?N!}*nSzi%9x%iuT`zf$o}%SA4TnRU@eYVr`he>Q#&;n*jKoWPI<qi4cC*E@S|;6eNB<Co~zn@~1qxyGXQ!P`%Y\nJFy+2CT7v*fP~c~CKM$-\ntJ%F179k|25Q$kA!AuS~6uupP8bmffczvymPlMZgV5THUB~KhgnQJ)wLZ#c6MY9_<=i$_ZzjK3heOkvHZaB&?1oIOx-\nOT#owwT&I-olG=Kdg%u75L$WO-aBVU4azVA#@>H+~jr(C(F)=zW>7QruyE^Y&)mJ;cRT(`%DMN(K(_9?bpp30B%7dbxVQcQv;WsH\ny;1|Lb^jmFX_itHhs{00ZpCw2|3+yw<b1B`Y@Q%oL{l0Y!O$Gl1uG0zo^qSTnYUQUB}H}#_^r!^gI9GMcA2%{CKJ1$w9E*#0fi2N\nD(`ERMka^AD~JDhE($BDA%(ZR|V87$_p4{Q4=T-KTJ;akhN~^mpuU2$NdE)OGkvJpeU%>3w_+N(?;;khDzBh-\n5P)ieyBs<sKQGUKSFFN?yRx3vyyxvdHRLZdFHcLC{xja@@HgtvW#HB#0a6u9E2WKtb9*X13;_?(kkXvrkH7@8=z5_#qhMSX%s5y&\ns|GxaD`lk!}FP4uCDe#+t5#?-bEFO88u1)Xtsn?P0g6WdNiC~7q17if4BsrLkJ;@N-\n&IIR<$ed@(rUZ@)8PRTnfpIa&k{0v!B;*T*bi+y3u;!wYROP8gMX`OrKyjH1~9X(@qXt=z3D6$+B4a1_HEJOTk6IU4^qXL$hpdXz\nhCvGL*BE=8ngKc%rF!JQtV&=DgxOnDzgRJ571LibEvF>)Y{_LkdQ$B{`N2^G2vH_Rz$paviX!Du>R%BLiD2(C<ow;%t`ceaEjSLV\nk2xDiryunM4bCGsJt|?9S%_DQ_k$sxs+2?d#sq=ZuQ{a)F;pKCq^(!EFLKMO)VNVJ7vGmlOAmYCt(6;TFvlLHiuwb}XLr`OG>K8x\n-~19M`)AH2|KCn=hHDMU9LrEK8j*&ZFn@2{7{p#dT;8Xl8|*f8}JmKy7PJPjJ+|Ccykn4(;;;@S)n-\nf%tdx6>48>wOi>~D5%7c>^LUg?9R&QRJ$RZRNjKesw=3q+RRGJ4Q@(Nyoccq*JLH199hX>D4BV6autfWUuPOnItu%na<pTO<*A2$\nuW;SO_|Q#C*(pVE$f=`ievWAc_0t&*)!jvDJ)oN;lD|5|N2An-uNrew#ZTO5X?pd1o6u-\n=*6|uSI;;uK+G#mYC($Fi%;=T#>#v0x)YID5p`#;UT5!Ixo!fX*tAATi)`3uBx?7XoZnWB~CN!n20hQ}1>RG|7n^4kw&j(h{x9f9\nwn);WgE}FZ~h>1ggYWS(sE>xlUHAyS+XOEqm8#|WbXmz!R&n`cP8_+H*g$_=Ilz!iPPFU_$e_r_d>cEN^A0Xi(8_BHE8~q>UKfDi\nCv(?(c*#TSXetmjd*t8iTAzMnVz(RIJ8;ohonfk!t@tT?}Ok>?OZ9ubuJ``jgdPpT@zbY_}A_2HJ3vaVBRL#{<$0@iLgz?2vvfY^\nHuH%CB%8a+M>c~A1I#$6>0@#IYk@Kc<B!h?vPJomBSzvfMRpr&X>X99suHb|Z(YP!uV;*|L5~W2Qw&HEzkPxp~6(kb#71;bcc5J*\n?R-jQiapAS9nT6z!svO<mbH}R(oFtd*k;fXiLfoUZEm`p16)M0oQc8DQm-\n9pAr%O2L&K1U?qqbn3lpCsiTwQ<(cE!y>H0qHG0|B9fuk1R#o3*8$$^x3zEUyjvSJWc#VYgo#uUmG#D2)jQ7i9g0_dQp<!}>?I^t\njuYozpL#PE2P)-Sm9Z1)EW8(6*kssOR3>vVNwSJ*5O!VU-\n~hzSy$F({*o~W*E24x@MjfmNRgzt;`db$vmUXNdfY4_czLCA`#iNnnZ-z2B}IncT|18NFN@XaiQ8WriSI%2X#D*>-\nQ<m>oW0S*<PLjR@$&SIKU+ql@jJi+=lJtjW<axQG%{%v?+k?%{T|QJ726Pn<4v1h}J?H>ryJaq<(s>_0s%acUOSw$>}0|!G7={4b\n79iAFhYzenCB!PP%uwQmI&D0x@#8+VODsV7Pl+!gQhrmL3VI^LRXp&(zXrL_^dkvH~*Q9_k3#k{;vDVevgQJ1UK<ni-\nM5*^^_67W5wJjR?y17K*7~b%Zl6iwdR_HPsyn+ujEEO!G0cediQdmxWDCcWRpHnW5$ClnMo^@9)|4V*a^i>{%OQ{rjz!I63h<c2`\n1|HS>;3AKW$hkDM4O5!sU?vG&d^mx`#Mou9rM?X{<IuhJ#WJf_x;K#<x<bOra9i0Ujz{~7nvw1ZPG($ABRgIne&JDQ30bk$)|!;4\n9EAL9(8)pu2>cW;7;%j<4M2^v1!RvIm`I~2(0jDpp7Jb<DF$t{@d^7n}i8Fa_A%937i*Ef1Y;*rJro&Rr54Yl7cT(3CljX+gTd8M\n5c<I6OSaxbh>EX>-\nUZJ7*lE$3XV@_5?yPXeJM&=X?R+($aB?4rsPypI!4wsAC3{82^#&c%A)AGU13Q8K~Utt;uZCoSUIhWsbkdyI0mUQy1B+zm4|ST6;\n=s!NHkJE$YFJq?dT$iKT4abXk^ocF#75vbGzCCgPBscFzGmlFlHT&zS%R4u86?QVVgE>u_z!Ni!rg*ueO9Wi#Wu`>a>+g^pUBtw^\nJ<GjHA^1Z9GmPisU!AFoTDyaE1l{{62@`AX%HuYy~1O7oWdNUeg+v(oZ4caAC(gs3G!l*@I4Ov%;eXyi<9Fz;>iZbOH6@+VZ0Kh%\n>RyIF3!>idJ9Wjxkj<AT`r5aMO)F5xW&B;-qldaq#Iffsh*&n50$Tx=@%RO48t0eKFl$0?QN*1=jDS-mckWSZ#WyZrTI-\n7j595O^Om~-CqgmN#mgd|rO0+cS-\nW*?y^2l6u3F)G1hXoScO`+{VWS<Hrkx(<E_^sdo9a2bUi_#juJt;tl=>Xu6ibIiiFZzN<X!7RBJO^V2}hUi*KL7iT9EJuI`v!H24\nTOoKLT?6TJ3(6$DEXhBIo8#P~5^lR089x5TAV=`REIZzzt}!21WVS-6q&+C<Fx`-UD)nXdIMMB5<%S74!Yogpx)-\n=n>Koes9BqV2PV>vIk6J;gS0$JfPAH#^XvsWZpp-%<MiIWAUK_tH0`gD4-\n1WSjdtY+awrMQS+An9=$#_oK2`~u`wZ!N`A<YccA!JzbF&Nboxc?F!>$8KIU!UoByS}_WlBh;Ay6@DjG&M$##JMOb#aYF%d#=~bj\n>;1W%lf%?9HO~n<I&ye%D7YH72(odrF`Bmo*jlZoWc!c`7BRCX^tM*<bbs7Mhu-FmXyB?{21MduXKO3w71%S`<^FbqiZZ=eQu0(L\nl~_mXDf<p>tiNMVZy1oHDEpQHt2Y&ezVK5JUfH<Eb<yYL47f?>-E+Xcvmp9@p4&}ckQit1$KVi)B2s-\nr!%ushs=$=Jev19ef&(UYGQw-wR`3!Ih`l;f2M5e&Yj^sn_x@dp;YPp!%OD2k-KYr10k!3zBJK-A;+f~9N?GT@$0sSjQ>D5yx-\n%$6BSj)VCl%<g!>W#;?QfZ6?RyKh$EAmv2VqwpEv=czz$spU^%pd$)#xHad>-\nVKV*ffoK90z01QTD9D#d7c5X$sWl?DG8+A6%z1wp*PywKQsWdXG*k&Wo_TVD$nM9kNheK@cFhBDV0xm~zJgnMcevMiHX2L(or02C\nXS=z3jpP3*qgDGBNo<`B%2Ef;dfUpBwe3c-\njtkG?bx~jJ$Qp$|_!Z*^BPcdXrdvElXLt5i${n{_~JBXV2Cny(@OC^}FRZ>eG^1#Y&%p%#M{a`00O)dvim(p2D$l6^ABjjD8VK{t\n8<u9S}cN6tBCr^`nT;RU63&a{gg!1eH9gJch*zwIl+lbMs!mk3zO7pW~<Q~<Ou0w;vGV+fo50Md44(yYv$r7V1o01`qgY8cU!ezL\n+&IQT|O4>?0KyiUOw0EZ!ZxqN5P)RiRYvJ5HQh&@X<I$L{vzA=c*&NYV_PZKteBN;S$g*e@4PgceLstcjm`ciL8SkWvC>b;M#|!3\n-u{;?>(LyjyCae?>hq6i?d8$m4(XSV0W=Ew$K=QQUtmza`2{x5Rc>9TOd%fX=V1}x+Tr`2suczJf^(3h`BVJ1LbwOE|*~#>i6(<Y\nB@~sv<?JFcnqp~YHN#dP9CR)<8yB<YtD_8x<6U~}G_$IfxCcCa$h5q<ZEM-\nXiO1IA=e&NJ>juBkoV<LzmymJFd%i)t_3REa8PT*D15F))gA(@+ELQ6BY-CU**4Ka|Rj5Br)?QIZ`QP+`A4mafEm=UO)DT!L`yT>\nmA)?Q|`52A@okeq#fHk!X{G>wq<e_~1zcSy7%vFf}?asRy&Q_3F}_TNzdp!0laUXB+oJ=0NfQq)Xcz)|Dy2wNyKlmz3p4!7o@Tlm\nP3`6ihge7cTj?i}{(7T~%bgB1%-\n#?)k7>7<C+j&<e`RN`a>@ve?X0&5lsKLqV*BvxIm_M8lrdduaRfCkTAVd3#D`a7}m5h0PBDB6MviUjR2<GR4x>pCr0Syij6!A6UY\nkTg?~I!kN}Gg#-\nTp`~wpH@;|G(+5RJrjmdoBrO7=;Fwr?b+QE;Xc}8NyPFcnyGK+eXFt~ZF^B4H(M;cZX<Op11)pd~b3@?MQ317ArTTXi21srTwV(T\nVU(eiS^T%bd_F-\n9M)KG4Hx$HL7`GNmex&F2lc?GYbWQGN*IwbTcJLXI(QAIQ>=A#;<_0rb<V3xRF2*#`?zmvY?d}hBFio6UhY4Z`KWdYZ$;{=L0UmX\nglC|aN@=Q^T%F<&6qFuYrC`ck?N*jl<AMQo*XNq@XjU_?3>mo-vFZIm0$xXBr}vhj${9H9oG1hHX*nmn;3+7O5IEnL4;b1KjK{N(\nFVRtL#I*BKkl&bkKB%KWEPV{FK=L#nFdJ`vyg#nEUsbxo2KRR=U;mUA%VX)jINNNmhph>xk$k{P?%^9R>Gm%2}kU43e<P!k+7k9s\nQ`f1BEjwXvs9y%jptf7#5a#m;i=BH{1~*Gbuko|`n3dEn4<{KvR_zG0D|Kxq*H-9+nUPB-VE<Y;8IXn(SMilVZ{_FMK2K6q$qo|E\n)puIQ73DN7uH)OhS&K^}Xle0!s@HTo7|YaCyO%iyt~1nH!31NU^>ZC=;E2we)dheO6yH&Y^UR8(0CP^KekL3=0S#3^(aICKf2;0S\nV~yQjUhzcxBtSh|$}@=4gv2G~wbtU?5oU>s#9A7Mw{bsc(c1U`PvodpF?8KOBU7o7nD%JiAL^+A9SCF&PDE+maSc3>MUtoaun54G\n2LC`UzfV+~gaJA>DyE?gbEh_gaC!I5c4H@?{YNhN2KZj%<&7o^4$Y^I>NEj6$^2INM-ua?7VBGHo^(Ox>XrA4JQ_HKdkz2FCzqE0\ni%Z!pM@2rIP8I5BYdS|%4T9O1jRIoy$ZQ+)TBkTTe4o!z}JgO^>V#_oWTR<!r(r0C)gn@&6f-\nDhuVHX#bj%`HM#=~Wu9hXcEL`~3qNV^#W@>wGLfxxmrpmE8Bq8m)?65oh*{6+YgOvs0K7yuTbnyHf)j?R<h6Xx7$HwZ}%ool?Eic\nDBQHa!(8ThQ2tyhd^KE9mAV@+|?(l^kb}G!B)9XQnzK{HPPpl=MMvalF1RE6m8-\n#b<UMK`9C;;@t8w;kPofs%?%T+80O>FXdGs`TX84uwh*rhrBP>tS{kv*#)m@4Eh2c&<jg*#mXRS5$RT~Vd+2+-\n<iAFbo#1}$))#pv&#O7f$0xMiBcZza<@xwEG(Oe6#gM+4CRY7zeK<3U`d{pSX&2e(#Fp#l0HL+sOPB=*;x?;%e+S>Tx)cbfYa`2j\noU7Wp!U17Sg`{`IputBY3I2`oB6B#MNGLld84%Uj!Zw>YH{N^(S3C4(2{XGyV%Sr_v>iR55>J_n7LC7IAce?{7T4c;*SXwyQqls#\nXh^@8{3%*N5?f9Y(4to0*T{rf)MACra|^JdRto>iq#dR7@!sxE1Z2N(meV+lRm)h=?I128(}9$^r#PjIc1?-\nde9R6*{5d)0AaizxPeIpshD?I0vW#0tFgI$$m}&10Gf}3vgwiwIc#~y8?k+rW$5Gk>sA-\n1GscL$!kc^ZC;bv{eT~GRwalcIoFBsi?8TP%|nmksj&tw`N`jxozSpz@?eSlsngb}&e!bhY_HBqQ>pBo@)Gwp+BXd<51((B=Lr9H\nkdCk)4Ei0BplG9aVVu%^=jKQylB3Y0dPPEQj)wszTXPx6VPM5@d!0xB2sSpni@sO?qyB6gXDB$$s}bc1<#NS#Yh@j@lV716f>>+K\ny{rfQ`CLu-\n9gn%HJ7Y@j8&fud=%rhwtxKV`x*O#x$cfu==TnP_=_wkf?a6Jdh?K~;uJOYC6v6cHaHm?2j~>b(&~%Xk!aU)?<*MIRUr%_~5HSmw\nU*ePA>(16in?;b?pps>9US{E@y)uOA(G!67#zL(OzCC9N9+w)a?i#M88$a?fZ9%YC7pmT&#Xhku966*0ITez3u&*@mW8ATgzo0b)\nGCV3iz6-@HQkb2wln3a6aZs`O(0x=G)dX;K~i=5~1Gk8W;HC#a-\nx=N|i{%1%%?X>txdOUtYnU)d9C8{U=CkUf!wyGhdPH(sjI=9(Vy^geU`i#=Jxv5M}cbS}!JDm|Oht?@33D-\nA`Zg6*RBhgA(1$8`KR`bF-HnH0xZIqg-a>7Jv#H8IT}d~hU+F!eO%H(f+^I^KMuxiL%3oFd06lH8xu+I~pfJD<5X-\nQLzaCcST_HFJU%MmSQxzFg@?{~(O1|3v>PmY36&9Ii$(g52x9)~)C%ZPi)|7;&bU3#4PeM7UlE99&Y4Bxv>k+ZNctdc=>}G9{-\nZKpjAsG8&X{l>DFdY^a|CDmsO#<s|(Ws)`C5kvXyTxZIqsZYfJyvzaLlLjktVtdaUY-\nK2m3y%mig`5^Ban0a+Ii15R<>KXA*Ql7CMy8u)#Nf25ja2dl&sUWn207f)yEkK}cv=`)N>43Z&Er+GwQ7(_%p^g(|?~6BXGtSm~R\nxptINMVle{#S*V%*D82dP}|iC{M|);B?CYTEmVYrEM8EOeeT4N=VCY)Qx~kKFJ~1E$0YATmk3GVA<0S+3gzb^T?6NL$EA;)R8*^i\n6S8{-?S@a8CUG)T^O-y9&9`nO1g$f){Li@GY`+V-JusI(^ZAMFDdfBOQX3=0toObny~w*J<+7B-\n12CL6ju(8;SMQ|Wob?HXUhZ?zH9gyog_)RaHSkd9U=wzSeMU$JlGycSgjB$;Z{V}K*Jwc&Lmkna{eaDUnj!9$?(UiBib9C`u^+i^\nmWe^2>)vSNhEXsjDNaIuw=IEg@oytz=|%AR*|ALV1KGxzUIP~v%r>6JJDJ~l6<xoz|SB8=x$JEWUej80K;zzY5_|XKUtxRZ<s}mk\nP7&edI3M}zjI8?oXKs)Q6Lv{Bx+=)SZ=vV(erTNA22U-\nEs@85eP%|p2Az8(botbuPP?<~8`HKRQjpe8VH=~4!ioe5X%g|jhA6Ly9lA&d00}5lBKFlF0JuI}7XAK}Z~6|rUIo*i33dWKK~Y04\npqGV<a1q`Cr7x(nkQT8S9z)ke6PCW1yPV2FR&2hIU3PK&SVRDjDXIW;7X_<;3OiOEn6D*D=E9Ce0a|8>$x<MEIPnk61=;0fcA)${\n=nhL*9&|dwWRL61Zdj<UI)pM}vb{`GkkwLt-\n({L+%uKZ;BnkjX=RaL{mYNTuu7t`<P)tPwEvebw@oZ#Ns$|S6rb4^!E<%b?*5GWb7+#|zg9L4=>B4R8)mrD^&MV3O!POe<EKlMxY\n9JS$bkaY-_WTxXq~8EK`{<P1s&%Buw^{|HoCK?pP6tD^^F87e%(3Sg+VaQPtME!O>JAqye2NdruBTh9&^_Rr_b(&qInn-\ng%kdP7Q`CJV*}t4<|065$2ZaA@uIz&~R{l}_!`<G&RZQ@}n$j&eRVga5Ax2cteY82~g1VTIlz1MA`CpnC+HMfIlgmQbNZp-\n`;?_oZ^B=GFN^Ec?Q}@2gC;Uockfb}b%2drOQ4gUiu@Ogizuzs6{n1!dXD&=c7Ygog$nGwapq4qCB%4!z-\nWYplA&m;CjUG^c7?W@HZY+`-6RWB)(O1GtBv2~Mf#+u+s?QF-Set7gn*hNU1pfsCP3J(c=5K_Frv*HfQ+p?4Bc2`CDUr-\n(`qrdo2IO`_HgDpLlcUxEgj)n{5jayzc+*y{!=6gm*+?R`po~*a_M#*<oC*b)xcN5UFE4U|S0Efh7{Hkk1pNi0Q4{t&AoL}Ytw?i\n)#5OhE`I+tCCl#JT&(koC>iKe7zdzDOW>=ItU&5sDX}1~_Pp)yFx?PE}7Q$pVH^7Ecm28XNBTRPlw!RF^6uYt)emTy+8N<+6W)-\n@<o7;I@zG8PvOr{oBDOjynZGBu8OzX09LqdfOdbs*no>#*;kOfrDDVIK+<c!eG2CSCo0|}atj=Uw?tLimOM(0BGgI$X_&TY#lja=\n!=zjyzcJMhDXU>^XD8((9El|ncsjBb&Zg6a!lj&b)+qpikI$uib_CcCzgx*W|lYfiKJtT~*6yx=H{185ryv29`1{v=Io7mxelQ4r\nVYHJTMJ0wtTPA$loR{<V<)5}p9|H5?%#XLtk~6?F_n-\n9Xy~1=s{Ds0l#8+vIh3<{(`S9$>xOs3mBJ?z1KDw!XjE&=ftF5FAW}Yer8ivAw>%eV2m$oI*%A20%l1vD>bqeQn;3O!V%s#UVpcN\n$_N^BojT;FG`_soXnh*ya0ki6`EwAb8aT1(FfxNZJwyj)SJ}{?Q8CRypurqo-nF#mni(~g}U$#G2A_}D9Yhgek6(eU;Y^(eN0NhI\nPce<-\n+l`3!|Bx=k7OMFoBPi^pp@@cX7_}}OVmHNh$AC8_3fn(QK>=YJs~}bIY@&4vxJiww1x%{N};gIV#%hLB5urA%XX#7Ow6?${2!uPx\n2Xn-c%j^AiTFTxx|$0-_+hr>S|0)ef{+y99&QtrEFx-\no!ep;6gzdu^REUH>a}>f@6o?ZsIPhm7<=_E&ZuhcUHkoF1Z_OMlSKCvWe+AGd3Y=6ynGc<d;Z$(ixeA_!8iTnaox0`+Y9@Cx1^|k\nzan=x4&T_iL;wx6mrixkKOZo7)K5c|Ke>sw?M@UgbWd&^1jt$_9Y+1mfhM)V*1<9zQ=7nG)!=`1O(8wr?z~r9RkQgeFXIMY=m+zk\n6#k{T65fx(HT!kI5jBH`RhUGrF$lq7`$eMX`k<ed>dAcGXDn{yJL$WTHQYv)fA}s1ko{dbtqULe>duj>pNmUqR2828ee8xxYLzWd\nNJ>PfqKx0llp4ObAGk?#N@Cu1Ved}7^micHY5NorhE6oy5Ft2jVdFXeT2eZn_7SXm#vUJyvlcT|sjgY93z4pb4Zal|;cv!=XCq^6\n|*?tep-gR(vF*WTzaH_5*<druyp(NjKqKYM+P)Ncdc6kb=teWwpMl>&O8C_rwTM^Hcp)j_1s$Z~|av)cC2x{1~?MHfJ<d%Ug)j`G\nEM`7cjU>xpH4+r9f=Yjiot?MnH!s)5nq3J~qF!3VLaJ+pqRL3;!kqnVMmAXc|@0Nf^8Zs&H(cFS_B<XTG9Z?`Nw?>nb35Kj$;BMj\n8gB6L2WJW_*unJ9-\no?4xVzR&MWw_>^}T6$6e*Sf4xVxB2%*vzS@&y#S5GONV2f>oN^*dE|Bp8nj?ssxj+vKXDc=^g6SKDuqRXrnSVFXQn+9$r%JRG-\n@~qeYqAHRFa)6S|sO%sUQa8<Ch?@A37hbv)Rrp?0jze^Xrd@A!XnMQ6BsTkjVyW^^1cGv)?mwn}a0XDwQJ=2C*;QlSV8P)4;-\nz#*b=Hbw|DYm=%;kwmv7(0LI?b*U~PLzs_Ug!cu7xSi>P9;=Pei<?RR`_7gL7}M59>5RuV9KTE86+wnp1#3%maVjNEx7m9f4iV6|\n=t87>^fu<%OK=@Bx%&Cc)CmNK>F`CZ`3mZi5H5`{l5>-\n51TQE)E3Ko1cAaYm>YOXoqh7uR!WMPKN!2GVmnYKdg5$I?$sqB(Q<xXSd>&wUQh2CY3g@@?I}kNQ_g8%Uom|+Ss|$$ET!N#{z^05\nb%Kg!9_Ql1oYjm4M#&~xc4hwb(ORQ`uy{g!^F@IJduZUo`j~7!3J<)gzjlg=(v1KDa%A7ZjQ@teaMDQUN%6Xvz8MNcdxu35nA;qO\nY-T+Z^t8UkTnJET^A)rPj46$u67r=1pZ3dx44Nz7J%ekcoBreH{aBg^x*}|`8@4c-z>`PJBxf6-\nl`h7F>3L48<*sxzz3tmuSU3B5&wnH^gF(wH_(>E%_0OP=LvU|(SieiUtDlBHcXer46xhcnjU~?sH>s1jTu5$D$HtUiXnpr&qfd!G\nK!|&+VN3-\n0vg*C5t!CUYBWq0JI$x1p1idvU{P`9aKiCQdiG=lxDccTJ_+A==hdBdu#)fyEmwoGk`AO@jhFG;qzZB|c?ki_e3e|q&cVZ{B!OGB\nyM7=k-\nw0%Ea{U@svHcQ4uTeQsRwlBmImM54xylS8{9Ex+FqLyTIK2vR=L@jjHL1ye<A<0*+geUWo=OnLmnh8P9t6vt2`b$#n5lg{CyD4m&\n}>C@cWL^B?#OnT<(z?+oA{gZU<eq_-ckv>27Ne|fFFhPRo_{AOkQ)3T??8hc&8?@(sA*<tQVlzCY_!wEq>{O<YjYzzA?trlUlPhT\nmg}sx+pPiBxvK=6+LKqPVg*ma}xQqfb)sKiSgt^6csve&^mRv7BkDn$^JsEd&+Q|JMQUQkQsz(}@-\nl+8H?a^`fhnYR6R5(4>+4Y|}Otdb?n`%a>*-B1dx=(i>*naWH;~Q&(IuS+^ze`K(v_zk$S12{n#5SJ0A*{y9+J1ber_@w-\n*+?05zDTs<s20JUa!#Rtz)_tzQ|?;L@wszrT`5T>F@(Q&|LL91R&3IaDv(h_5_07kXR}<fQL6X>$`a0L$w_rdiMKV%14@SN2zg$O\nk_SS|Mj#@9MCqk<>A}0y8n+<7V3nyfm2p%Gu%^SWu!*S(bo%5M1k88FV9tp8T$u8NWIqQ_TPZzxH)g<ta|5Z9uIAA<&NVuParM9S\n^x{^=gj6X52K*Wwv$}djWM6b>E!Hq$TEt|>jC(b=o_aQ8cg@SVM1*=LahhxMI!L_-\n7}bhaHTOc&p8&H#jem)1o}3*3p9CY4evsZ5j3;^<d}@j~1Z~4Jh4HOXAm2!Nj`vClKTy_OTO=to!tM}EI1j<RHLw>I$1r?4tpG--\nDA@lD>FygKl#R!oF^j-\nixEH#D29G)&=diZuF_&@eeb7xD<wF@d7OZLw?`^qpT*t1w@498w2yMUc>2CkJaOfv65)yn|x^5Bm=UQCSwlzLJ6V`K^fKs|hWA!X\n8eTmYiEN(w+##VsBLKy1^P#?m(Yl6lRY=oV{;X9?h9q)nJD*&Jb4kO8=aFCXZIX{msKm^D={#=2h3Hi<(5>)B4wt(#n9RNDUbnIV\nIeP@opR|lo1)_!A}`wpaewgt6wKPyl@5Lu^fZS1cP+df6<<OEyuxIeK!J{4dRldwmhEw230?{f!m{NkvD*p0xw*6;Rv#t>4v`b&o\nIkHjGK+bz$Jx~gsAtL4T`jp~kpd}JwN@|wg5?;6&Wu-pY7)8B%SchnbH_eOHt$!`@k{#b{2u)ge81{o6-\nO$>815P!;0n0oy>Wfug)ykF1bRtIUB;(}3aSHr<u!KwrRgzB8uDd7sXFGX%2i`_N@vZ|sFn;T?n$!Ui~R(#caDMU_-xBccP7F;f2\nL_+R^S-sg$ERECmXq0xXH0^e<Y>xd(ua{5Qq&9+`no~73^vS&tE(cAloh)E?v+-\nQn6Kdu5#DoEUOZpB8pO{K?GTuCaQmY~xJkg(fyd&;AbnHN7L!^$#TY{cE%*WbvOM5(^VM?%f?BkKWlGwb;51G~*SB{yO;Oji^!Hw\n<X6;ac&N5}Q-aX9Wmee)KYOrFl}%DYwGtxWRz7;S`mmu~7<PF#z3oz>yupZ|1SgX{ed@*my-Ev1iE=ZZclb-\nq0z{nXT8Vv|qLoZ>Jp<*EcKI|s)??~z^PC(t+LsIJtQ(q&HWCg(5v{$&SxI6$n40U%c_3^gi5YBqmeG8F^^wLCnidSSYAszNEke%\n8iiwE0MnNH5R?j0!yJkamtdFmkFHU&-C5+lI;}s8})&xY-LTeKkfsrn5C`BV(t89a?drMn8hPqX)Aw?wf90Yg(gbG4vVD^Gog{R_\nHWl1GkxqLUZjGQc|&_zqWm%rJmQw9f;E1reB<2jgFkz;mQi)oW~!lEM^0uwMr<toh#W?XtXDluB5x{ptg=J-\n+}EjhUQE1Rf8}IiryeA-\nMI`Wr@axfcpE4P^L?`yued?Rtl)CfXJ&l>s|GZ{K{Ac@a(}i~v9D8EF{u@!FL%#97ZjkQdfu^j=1`hBQC+k-d-\ntyCbPa{0YEh5YB$9qg@uCOYAbLj0%oa@oa}BD@8mcVLIdw?eU_p--AGknrvh!5|Ewq)|5PEkO?aENSt-RR=0;?qU<I<r8MTBhqGr\n=eJoYm|~@bA~jBxyz2=}NkIe_QXrNp7}9=`tfQbwxo7UK1ll_}7y1?5N)YImtDDcD~pm^9<Xs%QV<BN0T<{37D}f8e-\nZU<U9e3u{kPUO^vu@@VLXAI9ZP|bME;*)@e8IUGJQHl@<CJ7iLS1)Qb{HC`QV^p$$s>HuVxK-\nw+NOyid;7sPbuEvXkSHL{l)TXgtSgF#bYVPL0eD#?w65SBDLc@0NS2Dj)>R;!g7y*)m2`+JQ`KfjU7aMB`L493Y35qhgnGdN5(ln\npL2vRMw|g^srQT{eG>oRtg^haXrOtMH35hYM^#y-\nSMvRXz@zNJ+4zr?kEG*C{r6F67e0H>C!BE1w0mEjC=G#4#0SGN}Le9RS~xUvaMuNxAs-cr!v}HwjsJdf})b1=m5Y4pIRKJ-\n^pd+qMhVq>~g67g?4bBt~vx(PN@6jVWlvRR^WrYY;L%$Olj30DV5Ty#DQ{`f(46}-\nsy8on7FrQ<#xw$KXrfvL~`@G9&BzoZ>G1n1E0ptukT*2c;if70#oaHoLt_g;RN^hANYU0tCW)kgq~KKTdrFzVaEmTj`0t2P<3%j>\n|gq1g;>s1-Phi>K5ENlqYK0+W3*y4=<5MhO6C(PjCS3r7DVO8B|Ru=3EAnWxp1R+=`bL&pc_r1-\nIWhSfE?u2#uZn1&~`XnrG^F$&UP41?`!7qS>`K+`y|k39Zi_Oen%m(>wZNBYB%zgatN>%0BE^d!vB)8v!*0kgz(w*7#T{)%awMVs\n%%*nj(BIy)v(JdiyKhoTr>sl2&0NHirZxqKsYlrSpo`Js{6+EcI?$C2Z)FmmJILQ9eQC_7*B=E-\n<*3=wCS2N0dqF+!SIVye?C(b<9U63mSi4P_KO;_3quSz4>1=vvCXf3vVG^Ns+bGv;*v8$vMxu890En9;>@~1x&6Qvg_Q*_i;yrFj\nc#(y-\neY{D<mxJ7f=JHE0kH=)uF7QpXb@&Z;|{hgyvz4v|4xh`C#f{6luuNG7AccH)$g{HtSVV6!X#X_;vYwx1%>%Ivo&obOV&K+8Fly>e\n4>185ZXgRwUv#wQhX0sm_(!%bG1HFZL2J(Tr;>$4k;*i`Qnd-\n+k^CbOyN2v$7hQLc%YvcUqCf?|0pL#Ia_?@5h)n98}0{3c}s%!Fbjq04j9!ALkwy=tb|x4IO;CVDbqhOYSp3hb0hZFhI9u}GZ@L8\nr*czK)a@V8%nB7ztmwa${@gobT{9IfT0GOylDWO>YF@^3^i+)cI7!kks@2r9yzAfzrZ`?pJFyRJos??&GQ8jnu%=RC8%+#;2E`pu\nLm93X!D?Gn$&C^WY+B50M~&6Q!RMU5C`VH%$7mcvM8(NBf0HHUH6^0Rjfl(Dl!R1+FTb#2!^47@y=10_>Q#3{tDY#~bCb}9@Fbh4\nBP?gR2OwZcAZg*-\n>D@kIMhid6!;DDDou@H<dHvt^uBOS28;AZCRnCq}{l)G+r}ns&!=7`{j5T9bG@4nB6es!hOFV!i(9QnPc$|;g++4CPkpPHp5D)Lk\n9y2NEjr&%|SuAk#v7QTvaolPvuFZKmOAI4?;t^nm6(>V)?umEKWl@RF=-as?wdC+Y9!5Xzvb%%j{v&@-\nQ;09;XHl3b(IgPgRhd5|$|M4~F(+IYKP*5M*9qwGZol(R^OdkrRTKGV&n*DyQWYId0#-\nF+=VG<#sE^TzCa@2*BhNuLA6mgfMxiL`T|ftyKfQwDy6!-hy_HWx8?Hq=j~LpT0rzVM@TPzN25j-\n3PC($F>xkQwIn~jJ<3YGa=FcL}ItDD;nn&*Zr%(IiKA5j-\nF}^9Yjw~^b4h|NBUeEpW@wk)5Wzpe_90n2}1KpE1lNkGf+Ns?9t7#UqtGSD0=uy1WpybRfwBD|%vL{$2@x(O)rr4JHcwphvFjCjc\nOkM31zbjgSu|=utQ^Mhb^<1d3e&a&P7cE4ij#i#9!FE(#xzgZ73!rnGkAfaO$~dF1#JYx?stG)bMy2x$QKfI?2=zz<jZ`!~zh2IV\n`_G&GqZquUmKiAH5mH43lCCz;#S;B8k@h?tjxq;{3UJG0T@n;TrB%{@Dp?x&a{u|^nTJ=2qaGycx+<>Fl=GX%#ld-ZcgMP5q_c&B\nvG~cVt@9LUON~osNWW^vR2Clxb!~yBbC`Nm{XI1Pe8t#V2HOH7l-\n_x56$te<pLe3`))HTkw8~5|33B)#tSuckhaMU=nR{XO+Wf+xRQ{V%gvw<MIxsj^6r4_g!}53jXMUC;QO9G+^dEoQ{VXj>2R*l_xE\nyCJM6J;xLz4Q3^=WjYcAO@F(zkrkE_!E!36Jcrv;M}7YmmUOp`e!*wMF7u2DTfFH0rhJ$^RAWTD=z2fV0n@`BjdGO5&4ZY)?+>6T\n9FnF=5pBil5)d)RGyIs#i2{G^LO6`YaDE-l}(xR-|%-\n2?~o}6(SSf(1B`qq>dflUhzo(Fu%9Sz_IkV!woI%BUX`b2(6hNj>Ame+eSebH@^^k!5k}HtSywDv({SkvAJZCw;Cd|_2}dAZo*rI\nUAcZ?7FYAzvVOF#$Q+5OcyP*snR!8?TohiC;(L)61=g?dlk1s2HEJc?d!a|nV1n5;k;gty(h%W2&n#M*GPmj#2}-*>EjX<-\nMDXa$iW{QYrp|B1uW8z0Auu)TbnX$E7CM`6VhqMsV_3XNotD@tm{Ul#6{b?c;L9<ahQjT{s<VXUza?cXJRP#}WH!AJSkbM~I5E=J\nq@j`dGEtCwI*qMt4%?K?zbffv9|IGSXA_}xRM$Nil(T6X75@3R{6Uq%35eQ({-\nzW;kc36;2yohi;MM?9sYL3av%xxGn%Rdc0}PwBN)p9EqRQ7XtsTMiwJ1X{Wj0d@d7~RfjUwUwzN0Z&nN6#D5&9B7AjY-UU<qzyx>\nDLc9eyDY_*zltlKF$Bo-~-\n(rXUb#Eo?ENgeOI;B&uPX!6oV#UvsnEa>T>>`UX2hCo8HggFL;E8v+5tVz3U>!8z)7n(nL!6N{^YC_Rqal!|L9pqOp?mHCMq)T~U\nuuBv4RE*NrpuZv<PJ8~k)t8lU~A(7JzI<!?m`eC}NrP`frfa*0uR=Y|l+1(Jb+92@!4z{gAmlhb3^z}9BXd(afztnZqY^{|#GBZF\nIrSMCKmM%?Mb~Ggl`fAoG=aE_fQMp|!gRBk+WTEtr>M1k?3V609{PeLxD-\n(VyOZ(|6s&BoS+*tjrC$osSvI4L+AiHOx`s3mB=>P5#IiyKEuTzXa4ezy+MP1H&Z!P|1N3sNTol+!~W{78(!r=XSeSO(OLw$31K7\n4u<Wo!pBZ+xHS5G6U7A`<bBkgY9U6akcqMl4@_G`I(2ww`p|;CDeH-!gj|yRn3V#r=Ul79+uCtCyU>I+Car>0<8E-\ncqHh{*0N=P?_ePe=&Jdd+ALpQH`;|ilP`UVtcfNfkak#?5LFu_zcq%E)VORR*TK{?s9P0EW9abjoRfatBoUf#cCC1Oe9!t@O^e00\nuRgX;k5tqiWh|iKTIxL);hDs0n}J8kr$@ljusa=Bq<z(i?Y6*tFe5pvvA<`=HKVy-\nt0FJ!>)8e#KT4Wx}1@~wwPLFYNMm=1ZNFHOM?)nw<U`my>(9Hk13u<;~2xPWtL~jO-\n4Y~__DCDj$oi=!l~sGxWe(_eQxOe_(q>?&gNaco1*#E$vBrvX8k*4jmbvt^w|vWVromq?h&~8V!2e*Gh^Do>*8>Thh50lL-\n~~)&FtvOlclI$NZ~7!$#h<ycGHcaH!#q29$K`W%~L~DszaFK!W6aRY0OOeSeyI?64O(;aFJ<t`As4hw?X_S<M<n%DEUM~G4Xu8Nc\nsF@_|p{AtbfzolC}i*Wp>x|GnjOI<xn&qS{~5Tq(I%rE;b)oex?V#N9ceh{hSiCHH1{vEo5r1LOQ7!_KI7m9n&;rqYG5f(9}-\nIhM2~-\nL+$3@&AZC*{4`)#mDV1#(7E95X`n0#S8$uJ1_uus(+LmU^irYW8?G;mrmhR(e+4J0sw{oUg_*gsl141UX$uGrp*A5fJWn;&Ju%*(\nEHb4gigFq%L=k#^{(XPi;BMoA#ZMb--\n`59qsj<W~$_fQ&W|H+W2Je)pCVcf=I7{Z^4OVy5v%|7vI+N*INNlLKQ<&V?rfMaU%(6;_10@vkl(y*e`jakWr=(WtxQG#nPr5FtK\n=EYNGz!dq`ZAhHX^nt5mB&!}H2UEU5!g}_mq~#*x;g|XNmZkbOV|yrnH|-\npert_Ov_L<fNT(J7QYXr%)Rx6eaVtEzboMuC^b~<o3oJok+cg!Bbo--fVuI&(R1~vRg+Kg{s5I%~1KhPx5=(-\nsq#i~^e6PkZD@HbKrBZ!51WoZ4R6%eDaawO8XaZDRjcA)Gy)^_qDW>P>Z}ENpTmV$BNr`IkT+v-\ngmt?|ym=|F0=@fjp181{O9%Vgj0=Jm8?)X@!QkT?TN!~uSfA9EW$2+lv3Ks5}e&t4T#fn*O)ccKZZ!-\nPA`(>{$QLh6j#wfj*czq;Pvb=qh-\ny2~`{0lhQmI6R%9A|$|@@s~LQ<(Kezn|bx`T>a_*H6dsLc$8>e>VNz%nz;Dr98#sW(P+v9S9S^Q)@H#?8AkMN5b0dZjBE2;+n$aJ\n+6(zdt5Z!?6*-WHv>?L0tG2_E^NlDp0Z!gY;k#mXfm-\nA9w27?DyIE;<1SfLt#(kNEt^`=pXjYkoRo=^s>3<sl;jJw;pmoefamucVRoj`nca%4ez>;06EX`?fsq<2>XBufkYo^|4+dP6D^`q\nimOq_3jB?fu)V5=D#z2ajVC3dR<Rm2r)8v^h^K&~{NahQhF{6oz)+N5b=&g)AAk%|Mk7B?wJ31KV-Tv1Z=L8kJnT(Ei)1~kq6Qt?\n`F-lMN9HgBm_sKY}a8j#6MLqmy{q|`0w-|ugjAa~@J3FJWi#~f|Igh#1ll7b4-\n^%>9YOhPL3M&$z1j4F#*L1oeHLZ@9$>*B!#|_Wwsa&`Fl7H+BPhQrUYmQ?G;8BL33~HQLl;IB#%o+Tn{6Q7rTuT%7wqjP!beXc*p\nLee!f(T`hf^oz`lS>*IJrDCm1-\nhC@b3cqA&cyiX00!lT>~Vkk#N@6Jv<_rIv4HjkV&9SQY~>UsZrjth(CfQu(V`h!Y<caee)i?CD~L4~Q<a~5+#UBDk*TdfPU?i5D3\nRq7e=I5_(1t$j?)O6c>N;U3#g|DjP1x$5ei^+tT}(3z4dIJ3LM;x|NWO^boFdV!I-!r*_Et195b@UB>pc?8{{Z%5`sIqe1{-\n}YpM|!lr-\nr+Og3I&uj9=%DXom?|cz}`7zMvu<%>a0g&}KAGiCWjFOBNLYjH`xkD(K_G!y#M(&>e<Y;^{zK+JRjb0wguVm80q;0T^g58a3M~ir\nth#Bg<%xJHB`*xf?8s>-<-\nttxQ@t;Ge?n(92#pcd8mtdl80#1U3C*l(Z#V_`g@K1xsMtsl8pOxnE+%DsZF1)4!A)c9(cb)$%e`zqtbmGOjB$&2NP(hF)}2{Hcb\nnYK@jJ^;GeXf1@c0;hb_VYDDXDxI|&<w^g$!45i}h-TpO3VN)`?-\nFAn)kpcX;d_F&8rX^fI@P$h$V2ePLL@;}Z%lFQz#k5#3QDqyFU!dR7=?ACqm;L^CZtH`_7-U;!nz+MJZA-otQ{=xiwO@YBj1W`1z\nY*v)k&OG44W_qy)+;Kwz1_3Odk{{dORkc@AKQv+_H^MJE6c>gH^iSQZLtvGCZyFy&Gw)a{JuZLfg56V>W4>mVPxa;<U&*udDE))L\nKYF0XVzlbM`aaa7PE#(WH`GT^TR1Cs8u9NLY%G@rWrlnKFm8#U-N4-<*lRglUikPp}xNl>rJP56i~Uf2BQkeq*~~T<(-\n!8I7k+XQzYx>tc}O^90?^TuhXMzE)v5#vo)<mpY4d)Pzb4YXk;a2FnN{(>!*fGF77HawT^bTaKcWxgO!3N>?`eO(n)G>ljkxMJCi\n$!tU2*rVr|mMyKQol;UQ~WYTtjg4~GWGopkNHDE%?YMe#i^)+5$`YU8TxG>2#+GQ)|o3%9+rq}(C_7la%wP*+}<r&3hjd-\n<hjy%iQ6hewywK{`78<i#e!>eVgjDAsH<btW&Y3At4PmCj8%9y)^!*u8h(eV9wVX_FF6s=AnrEWPJ+sE`}<K8;VZVHNflJT;lx=A\nMJM>~bm)haMiM$2E2t-vBJ8qD*?dJv-\n^AV$_OSIM`F6mL{%qIc)Z^G@0H^mROVRBUSRmTjE5#k76SpXTZ{*PuC~DcldYwWBK87zJ|L4UzAX%j`eetE(p=^7StAX7OKu%tN~\n{lN4Kd*UsJ`^1o(FVe?uRXN<-H3@n0{)-\nWbfK2AxyLZ&DxiwN=d{xM5Jc<(W@uC&rO%QhJ4;YQ@yZm=C4O9Nl!(T8RqGS0N5yXApp0UoS6caQXrl%BCo|_rKmBcTc+uAt{2Ut\nfPriQUUGE^t7*m0qsUfWjgUNP%lKX5%f)n?H&@U?eK!Y*Fdd+9<*!@fdyI_{8c^m3PbW?f6^ltJy2=OC+v7nR}3VWTbdgJ?&7zij\n(R*iT)0^C|CrQQi%~xvx}U^|U539pF$)%P?^g7~u*1{tL_7}ua5Gf9!6i;tbDbJyntkQ$Yj!7>Loeqm&?v7oSMthT>W=5;RYl*Sb\n>9eO?<=8i0=U~3^uDY|2^rOPFwsCW@(p9eAFoVnO+?WIC1?#oysSy6rVTo>n&Y_s2>b%<N4I=oZh@{*dLY+LyS%6ftWTI1!v*G;j\nat-$3Ba?z1k8F*zfGdKt!4D0Sq+K{F6OU-kf5)Iq)t6%=Az+yXhn6gl}@~iasxouQw5J4B#mhpwj!1=?%_wNoeG@Y)JiwxUJVlrw\nCqryn_e$LDXGAibuXj)zspH<GNjHN$%z?Wp>bobNZCQt4JXPEIkRSPDc`x)jjwQT97Qc2F5l@G9!9Nx9B`DWYhj6`sS%?XAofZ)v\nT`K9TgDa3w2>T_mAp50A0nH>gjq7=a2#4q%-v>RJpeWWMP#fS?&jxAJvjWcwtq*9%W--a)31)`MF)(YK9inMN+Q#)P@R&+kWZ7Oe\n^v8STAJ~Lb-?Y%V7=|f=+Tvl=PmyDwto1U=%*C_lQMng7(_4R&%+xM)1T#~RjDj8JgrY@-\n{f)fzNahtd4D?k52=FqKDHzO6+hdg&SWSq&V*6^ZFAY3ANNeQORYufRf1;t3ADq6EUc*oQ1e{siFsRV0QpK$4BdZ{eoO(9A)<*b2\n33YH0=DRVRMOxiaUZ;)`d6~TQ6q7yDTzy{q_`%ML<upmgDgeOt+P;mbeQ~f!nPCmh6#A-=w-5QGGn9-\nNo<s&++j(9E6jiTm(FdI5l{hgvl4|+_1;fFS4VOwsDY#b=;-B<V3@6b?e{jW!AyjYpO{0b!<eBP42I&x4-\n>w<5hH0J3M$_qlc9uNZ2%!Iw7^KwpuyL1=@(w|8)$8MR{`Psa(#OF87(3I?+Tz>D@(Wg(N(Z;Gh`uRnaG+QYo<2=3n!d)uQ0Bl6T\n+l(H+W?yE!LL434q?$7XdVHsi(-F96r$y`u<K{zaf#rW1Wfq$d?v9Vu71~=2f1gI6<+*e<w;OB-\n8`Wta?(Q)1ebxa}o8+;lxs_{ser?(DFK(03~Q|H7)_DLyy`C&FL=(N{#zZo7moG$(EMmK$ihD+|2A|eb6&8$2XkVcu3Q+93=QL!C\n&B)5E8#xn)ft{G#cWGtoSc^@pYX!_1J_0Y$Q>6eh?^^4+#QPYK<iA8Nn-\nd)|gMl8eZF)i6Ezp`z>rbCsmy@aCnf(nf+^<_HE{rr^6c4j^>Nr)6^lBML!^8`oBYX&--\n90U;JbE^@bn5(Y>c1{y7MLF@M~Uq~7X_ukgp;$PIs-AKvSX{C}Mj^Lhk;!}F6bc0YYjro`9&z#nXWkPl*&dADPdl>%y*RPvynJDi\n^HuSf1D5K|18fwrMF1z}heMFpWzS*zxJ*gxE}aDCeoe9)IwCHIve6bmsI*HHl>AD>RB^c-\nMuz9QK2u;`f;8fktq!eV9S(U*O7_||93nTm!1&x!U#J&e)TW?VaVg#4p+PdB9I-\nBKgZmuwoA+B$jR#~xGHsX<rE3GI@BrTTAR<xC7uDxF#&Rvjw%iqWY7MNBBdZTOJ&I(?N@Qda|oh7UYah25l)-kt%G1<#!-\nm}}*oRny*4LUEN#N<rup!bVSQUeXjQnbwIFIQ>uZ^#ZJxX0_32B;lVz$cr>M)z?c@cQ)LWv+B8+;dPimWTno-\nG0c$$o+Y5Ejm9oKN&}5s7S|L?B*NALKV9(fC$W}Yyz@S9E(exkrE%txrX#uF3<%T~w-\n*ib4hH~g1xlz+CSoI=v&R%}$LvoAx#=UfF5x)(`70A}dplE^--\n{B=CRDL4T57~=>_){W&Fx}<G>%j9w7EKP1Bvo*s;uDhiOJ~%h;UKU{5)x3)26-\nHn?n;=S!D)7$b7*VV(=7Yzbt9XKtfsEJ`z)o#0(>E=1`5Xy>EK@-x=HIbm}wqoiwC2q3st;o5-\nHbDKlB>1C6j)Z<B#Y!itS92hv3Rd`*<h8DuJA-V!0V1jbibC`O2~&b!#+rZe;&Cug-\ny))?Z}Z1c4T=$1Tln|a=tPu@30uQAj&3avjaJ-^4H{6n9AZ#KC}_<tSy|MWk5Gi9s\n'

def load_map_data() -> 'list[dict]':
    raw = zlib.decompress(base64.b85decode(''.join(MAP_DATA_B85.split()))).decode('utf-8')
    maps = []
    for map_id, name, season, coop, coords, stages, items in json.loads(raw):
        maps.append({'id': map_id, 'name': name, 'season': season, 'coop': coop, 'coords': {key: tuple(value) for key, value in coords.items()}, 'stages': [set(group) for group in stages], 'items': set(items)})
    return maps

MAPS = load_map_data()
COORD_OVERRIDES = {'garden-season-5': {'camera': (5.59, 90.03)}, 'hangar-season-5': {'pipe': (87.37, 7.49), 'road cone': (8.6, 91.84), 'plant': (92.89, 4.36)}, 'kitchen-season-5': {'pipe': (9.19, 10.44)}, 'city-hall-season-5': {'motorcycle': (9.0, 56.27), 'tower': (6.45, 17.29)}, 'hospital-season-5': {'cane': (5.56, 73.84)}, 'court-season-5': {'binoculars': (7.37, 92.43), 'coat': (6.46, 56.45), 'wheat': (41.34, 5.82)}, 'reading-room': {'globe': (6.98, 24.2), 'ball': (7.44, 80.2)}, 'amusement-park': {'bubbles': (8.37, 39.91), 'teddy': (5.35, 74.86)}, 'repair-shop': {'pipe': (4.25, 38.06)}, 'ferris-wheel': {'crate': (11.66, 92.23)}, 'aquarium': {'penguin': (61.04, 91.9)}, 'museum': {'gold coins': (7.76, 87.66), 'vent': (9.85, 5.89), 'rope railing': (67.91, 58.75), 'crescent moon': (78.11, 15.92)}, 'courtyard': {'notebook': (5.72, 68.65), 'pot': (77.25, 57.94), 'fruit basket': (42.97, 61.76), 'steak': (21.08, 67.6)}, 'garage': {'lounge chair': (9.88, 62.78)}, 'ship-deck': {'mug': (89.62, 75.89)}, 'attic': {'mug': (65.87, 82.93), 'socks': (34.08, 87.46), 'curtain': (3.92, 36.99)}, 'ballroom': {'picture frame': (6.89, 21.68), 'snake': (12.17, 41.61)}, 'market': {'newspaper': (12.42, 88.6), 'telescope': (9.57, 51.74)}, 'inn-season-5': {'target': (2.88, 51.33)}, 'cafes': {'clock': (92.18, 9.46), 'flag garland': (7.82, 14.83), 'ladder': (3.55, 37.89), 'star': (5.77, 3.4)}, 'luminari-citadel-day-2': {'carpet roll': (9.19, 68.66)}, 'tree-of-life': {'bench': (6.52, 57.34)}}
for scene in MAPS:
    overrides = COORD_OVERRIDES.get(scene['id'], {})
    scene['coords'].update(overrides)
    scene['items'].update(overrides)
ALL_ITEMS = sorted({item for scene in MAPS for item in scene['items']})
SOLO_MAP_COUNT = sum((not scene['coop'] for scene in MAPS))
SOLO_MAPS = [scene for scene in MAPS if not scene['coop']]
ALIASES = {'gift': 'gift box', 'present': 'gift box', 'boat': 'sailboat', 'sailing boat': 'sailboat', 'bird nest': "bird's nest", 'present box': 'gift box', 'glass': 'broken glass', 'motse': 'mouse'}
ACTIVE_BUTTON_RED_LIMIT = 115
FAST_REC_MIN_CONFIDENCE = 0.45
TARGET_OCR_SCALE = 2.0
POST_TAP_SETTLE_SECONDS = 1.15
TRANSITION_SCAN_DELAY_SECONDS = 0.4
STAGE_END_EMPTY_SCANS = 6
LEARN_TOUCH_TIMEOUT_SECONDS = 25.0
LEARNED_COORDINATES_FILENAME = 'dreamscape-learned.json'

class DreamscapeError(RuntimeError):
    pass

RU_NAMES_FILENAME = 'dreamscape_ru_names.txt'
RU_NAMES: dict[str, set[str]] = {}
EN_TO_RU: dict[str, str] = {}

def load_ru_names(path: 'Path') -> 'int':
    if not path.exists():
        return 0
    count = 0
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if line and not line.startswith('#'):
            if '=' not in line:
                continue
            english, variants = line.split('=', 1)
            english = normalise_en(english)
            if not english:
                continue
            first = variants.split(';')[0].strip()
            if first:
                EN_TO_RU.setdefault(english, first)
            for variant in variants.split(';'):
                key = normalise(variant)
                if key:
                    RU_NAMES.setdefault(key, set()).add(english)
                    count += 1
        continue
    return count

def normalise_en(value: 'str') -> 'str':
    value = value.casefold().replace('’', "'")
    value = re.sub("[^a-z0-9' ]+", ' ', value)
    return re.sub('\\s+', ' ', value).strip()

_NAME_INDEX_CACHE: dict = {}
_RU_ENDINGS = ('ями', 'ами', 'ого', 'его', 'ому', 'ему', 'ыми', 'ими', 'ой', 'ей', 'ий', 'ый', 'ая', 'яя', 'ое', 'ее', 'ов', 'ев', 'ам', 'ям', 'ах', 'ях', 'ом', 'ем', 'ы', 'и', 'а', 'я', 'у', 'ю', 'е', 'о', 'ь', 'й')
_LATIN_TO_CYR = str.maketrans('aceopxykmhtbr', 'асеорхукмнтвг')

def cyrillize(value: 'str') -> 'str':
    '''Latin look-alikes -> Cyrillic, only for words made of look-alikes.'''

    words = []
    for word in value.split():
        if re.fullmatch('[aceopxykmhtbrа-я]+', word) and re.search('[a-z]', word):
            word = word.translate(_LATIN_TO_CYR)
        words.append(word)
    return ' '.join(words)

def ru_stem(value: 'str') -> 'str':
    '''Crude Russian stem so that Карты/Карта, Шарики/Шарик match.'''

    words = []
    for word in value.split():
        if re.search('[а-я]', word) and len(word) > 3:
            for ending in _RU_ENDINGS:
                if not word.endswith(ending):
                    continue
                if not len(word) - len(ending) >= 3:
                    continue
                word = word[:-len(ending)]
                break
            if word.endswith('к') and len(word) > 4:
                word = word[:-1]
        words.append(word)
    return '~' + ' '.join(words)

def build_name_index(known: 'set[str] | list[str]') -> 'dict[str, set[str]]':
    '''Every readable label (English, alias, Russian) -> item keys of `known`.'''

    known_set = set(known)
    cache_key = len(known_set), hash(frozenset(known_set))
    cached = _NAME_INDEX_CACHE.get(cache_key)
    if cached is not None:
        return cached
    index = {}
    for item in known_set:
        index.setdefault(item, set()).add(item)
    for alias, target in ALIASES.items():
        if target in known_set:
            index.setdefault(alias, set()).add(target)
    for label, targets in RU_NAMES.items():
        hit = targets & known_set
        if hit:
            index.setdefault(label, set()).update(hit)
    for label, targets in list(index.items()):
        stem = ru_stem(label)
        index.setdefault(stem, set()).update(targets)
    if len(_NAME_INDEX_CACHE) > 64:
        _NAME_INDEX_CACHE.clear()
    _NAME_INDEX_CACHE[cache_key] = index
    return index

def create_ocr_engine(lang: 'str') -> 'RapidOCR':
    if lang != 'ru':
        return RapidOCR()
    if LangRec is None:
        raise DreamscapeError('Установленный RapidOCR слишком старый для русского текста. Выполните: python -m pip install -U rapidocr')
    try:
        from rapidocr.utils.typings import ModelType
        mobile = ModelType.MOBILE
    except Exception:
        mobile = 'mobile'
    attempts = []
    for lang_name in ('ESLAV', 'CYRILLIC'):
        lang_type = getattr(LangRec, lang_name, None)
        if lang_type is not None:
            for version in ('PPOCRV5', 'PPOCRV4'):
                ocr_version = getattr(OCRVersion, version, None) if OCRVersion else None
                params = {'Rec.lang_type': lang_type, 'Rec.model_type': mobile}
                if ocr_version is not None:
                    params['Rec.ocr_version'] = ocr_version
                attempts.append((f'{lang_name}/{version}', params))
    errors = []
    probe = np.full((48, 160, 3), 255, dtype=np.uint8)
    cv2.putText(probe, 'OK', (40, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    for label, params in attempts:
        try:
            engine = RapidOCR(params=params)
            engine.recognize_txt([probe])
            print(f'OCR: русская модель {label}')
        except Exception as exc:
            errors.append(f'{label}: {exc}')
            continue
        return engine
    raise DreamscapeError('Не удалось загрузить русскую модель OCR (нужен интернет при первом запуске). ' + '; '.join(errors))

SCENES_DIRNAME = 'dreamscape_scenes'
SIGNATURE_SIZE = (60, 96)
IMAGE_MATCH_MIN = 0.8
IMAGE_MATCH_MARGIN = 0.06
SCENE_CHANGE_LIMIT = 0.55
MAX_REFS_PER_MAP = 3
SCENE_REFS: dict[str, list] = {}
SCENE_REF_FILES: dict[str, list] = {}
CUSTOM_MAPS_FILENAME = 'dreamscape_custom_maps.json'

def _custom_scene(entry: 'dict') -> 'dict':
    return {'id': entry['id'], 'name': entry.get('name', entry['id']), 'season': 0, 'coop': False, 'coords': {}, 'stages': [], 'items': set()}

def load_custom_maps(path: 'Path') -> 'int':
    '''Maps the user created for scenes that WoSTools does not know yet.'''

    try:
        entries = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return 0
    known = {scene['id'] for scene in MAPS}
    added = 0
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, dict) and entry.get('id') and entry['id'] not in known:
            MAPS.append(_custom_scene(entry))
            known.add(entry['id'])
            added += 1
    return added

def create_custom_map(path: 'Path', name: 'str | None'=None) -> 'dict':
    entries = []
    try:
        entries = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    if not isinstance(entries, list):
        entries = []
    used = {scene['id'] for scene in MAPS}
    number = 1
    while f'custom-{number}' in used:
        number += 1
    entry = {'id': f'custom-{number}', 'name': name or f'Новая карта {number}'}
    entries.append(entry)
    path.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    scene = _custom_scene(entry)
    MAPS.append(scene)
    return scene

def scene_crop(image, layout_transform):
    height, width = image.shape[:2]
    left, top, right, bottom = scaled_rect(width, height, SCENE_RECT, layout_transform)
    inset_x = int((right - left) * 0.03)
    inset_y = int((bottom - top) * 0.03)
    left, right = max(0, left + inset_x), min(width, right - inset_x)
    top, bottom = max(0, top + inset_y), min(height, bottom - inset_y)
    crop = image[top:bottom, left:right]
    if crop.size:
        return crop

def scene_signature(crop):
    small = cv2.resize(crop, SIGNATURE_SIZE, interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (5, 5), 1.5)
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32)
    channels = []
    for index in range(3):
        channel = lab[:, :, index]
        channel = channel - float(channel.mean())
        std = float(channel.std())
        channels.append(channel / std if std > 1.0 else channel * 0.0)
    return np.stack(channels, axis=2)

def signature_similarity(a, b) -> 'float':
    weights = (0.6, 0.2, 0.2)
    return float(sum((w * float(np.mean(a[:, :, i] * b[:, :, i])) for i, w in enumerate(weights))))

def load_scene_refs(directory: 'Path') -> 'int':
    SCENE_REFS.clear()
    SCENE_REF_FILES.clear()
    directory.mkdir(exist_ok=True)
    scenes_by_id = {scene['id']: scene for scene in MAPS}
    loaded = 0
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp', '.bmp'):
            continue
        stem = path.stem.split('__')[0]
        scene = scenes_by_id.get(stem)
        if scene is None:
            try:
                scene = resolve_map_hint(stem)
            except DreamscapeError:
                print(f'  Картинка {path.name}: не понял, какая это карта (переименуйте в id карты).')
        image = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            continue
        rect = detect_scene_rect(image)
        crop = scene_crop(image, rect) if rect is not None else image
        if crop is None:
            continue
        SCENE_REFS.setdefault(scene['id'], []).append(scene_signature(crop))
        SCENE_REF_FILES.setdefault(scene['id'], []).append(path)
        loaded += 1
        continue
    return loaded

def save_scene_ref(directory: 'Path', scene: 'dict', crop) -> 'bool':
    refs = SCENE_REFS.setdefault(scene['id'], [])
    if crop is None or len(refs) >= MAX_REFS_PER_MAP:
        return False
    directory.mkdir(exist_ok=True)
    name = scene['id'] + (f'__{len(refs) + 1}' if refs else '') + '.png'
    ok, encoded = cv2.imencode('.png', crop)
    if not ok:
        return False
    try:
        (directory / name).write_bytes(encoded.tobytes())
    except OSError:
        return False
    refs.append(scene_signature(crop))
    SCENE_REF_FILES.setdefault(scene['id'], []).append(directory / name)
    print(f'  Картинка карты сохранена: {SCENES_DIRNAME}\\{name}')
    return True

def match_scene_by_image(crop) -> 'tuple[dict | None, float, float]':
    if crop is None or not SCENE_REFS:
        return (None, 0.0, 0.0)
    signature = scene_signature(crop)
    scores = []
    for map_id, refs in SCENE_REFS.items():
        if refs:
            scores.append((max((signature_similarity(signature, ref) for ref in refs)), map_id))
    if not scores:
        return (None, 0.0, 0.0)
    scores.sort(reverse=True)
    best, best_id = scores[0]
    second = scores[1][0] if len(scores) > 1 else 0.0
    scene = next((scene for scene in MAPS if scene['id'] == best_id), None)
    return scene, best, second

def scene_similarity(crop, scene: 'dict') -> 'float | None':
    refs = SCENE_REFS.get(scene['id'])
    if crop is None or not refs:
        return None
    signature = scene_signature(crop)
    return max((signature_similarity(signature, ref) for ref in refs))

def ask_user_for_scene(candidates: 'list[dict]', labels: 'list[str] | None'=None, crop=None) -> 'dict | None':
    if SCENE_PICKER is not None:
        return SCENE_PICKER(candidates, labels or [], crop)
    options = candidates or sorted(MAPS, key=(lambda scene: (-scene['season'], scene['coop'], scene['name'].casefold())))
    print('\n=== Не могу сам определить карту. Выберите её один раз — дальше узнаю по картинке. ===')
    for index, scene in enumerate(options, 1):
        label = scene_label(scene)
        print(f'  {index:2}. {label}')
    print('   0. Пропустить (подождать и попробовать снова)')
    while True:
        print(f'Номер карты (1-{len(options)}) и Enter:', flush=True)
        try:
            raw = input().strip()
        except EOFError:
            return
        if raw == '0':
            return
        if raw.isdigit():
            if 1 <= int(raw) <= len(options):
                return options[int(raw) - 1]
        print('Неверный номер.', flush=True)

def normalise(value: 'str') -> 'str':
    value = value.casefold().replace('’', "'").replace('ё', 'е')
    value = re.sub("[^a-z0-9а-я' ]+", ' ', value)
    return re.sub('\\s+', ' ', value).strip()

def load_learned_coordinates(path: 'Path') -> 'int':
    '''Merge user-taught item coordinates into the bundled map snapshot.'''

    if not path.exists():
        return 0
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DreamscapeError(f'Unable to read {path.name}: {exc}') from exc
    maps_payload = payload.get('maps', {}) if isinstance(payload, dict) else {}
    if not isinstance(maps_payload, dict):
        raise DreamscapeError(f'Invalid learned-coordinate file: {path.name}')
    scenes_by_id = {scene['id']: scene for scene in MAPS}
    loaded = 0
    for map_id, item_coords in maps_payload.items():
        scene = scenes_by_id.get(str(map_id))
        if scene is not None:
            if not isinstance(item_coords, dict):
                continue
            for item_name, value in item_coords.items():
                item = normalise(str(item_name))
                if item and isinstance(value, (list, tuple)):
                    if len(value) != 2:
                        continue
                    try:
                        px, py = float(value[0]), float(value[1])
                    except (TypeError, ValueError):
                        continue
                    if 0.0 <= px <= 100.0:
                        if not 0.0 <= py <= 100.0:
                            continue
                    scene['coords'][item] = px, py
                    scene['items'].add(item)
                    loaded += 1
        continue
    ALL_ITEMS[:] = sorted({item for scene in MAPS for item in scene['items']})
    return loaded

def save_learned_coordinate(path: 'Path', scene: 'dict', item: 'str', percent: 'tuple[float, float]'):
    '''Persist one coordinate without modifying the Python program itself.'''

    payload = {'version': 1, 'maps': {}}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(existing, dict):
                payload = existing
        except (OSError, UnicodeError, json.JSONDecodeError):
            pass
    maps_payload = payload.setdefault('maps', {})
    if not isinstance(maps_payload, dict):
        maps_payload = {}
        payload['maps'] = maps_payload
    scene_payload = maps_payload.setdefault(scene['id'], {})
    if not isinstance(scene_payload, dict):
        scene_payload = {}
        maps_payload[scene['id']] = scene_payload
    scene_payload[item] = [round(percent[0], 4), round(percent[1], 4)]
    payload['version'] = 1
    temporary = path.with_suffix(path.suffix + '.tmp')
    try:
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(path)
    except OSError as exc:
        raise DreamscapeError(f'Unable to save {path.name}: {exc}') from exc

def find_adb(script_dir: 'Path') -> 'str':
    candidates = [script_dir / 'adb.exe', Path.cwd() / 'adb.exe']
    for candidate in candidates:
        if not candidate.is_file():
            continue
        return str(candidate)
    located = shutil.which('adb') or shutil.which('adb.exe')
    if located:
        return located
    raise DreamscapeError('adb.exe not found. Put dreamscape_test.py in the same folder as adb.exe.')

def run_adb(adb: 'str', args: 'list[str]', binary: 'bool'=False):
    command = [adb, *args]
    return subprocess.run(command, check=True, capture_output=True, text=not binary, timeout=30)

def choose_device(adb: 'str', requested: 'str | None') -> 'str':
    try:
        output = run_adb(adb, ['devices', '-l']).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise DreamscapeError(f'Unable to query ADB devices: {exc}') from exc
    devices = []
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == 'device':
            devices.append((parts[0], line))
    if requested:
        if any((serial == requested for serial, _ in devices)):
            return requested
        raise DreamscapeError(f'Requested device {requested!r} is not connected.\n{output.strip()}')
    preferred = [entry for entry in devices if 'model:PJX110' in entry[1] if 'model:ONEPLUS_A5000' in entry[1] if entry[0].startswith('192.168.31.17:') if entry[0].startswith('127.0.0.1:') if entry[0].startswith('localhost:')]
    if preferred:
        ip_entries = [entry for entry in preferred if re.match('\\d+\\.\\d+\\.\\d+\\.\\d+:\\d+$', entry[0])]
        return (ip_entries or preferred)[0][0]
    if len(devices) == 1:
        return devices[0][0]
    if not devices:
        raise DreamscapeError('No ADB device is connected. Enable Wireless debugging and connect the phone.')
    raise DreamscapeError('Several ADB devices are connected and the phone was not identified. Run again with --serial DEVICE.\n' + output.strip())

def capture_screen(adb: 'str', serial: 'str', output_path: 'Path | None'=None) -> 'bytes':
    try:
        result = run_adb(adb, ['-s', serial, 'exec-out', 'screencap', '-p'], binary=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise DreamscapeError(f'Unable to capture the phone screen: {exc}') from exc
    if not result.stdout.startswith(b'\x89PNG'):
        raise DreamscapeError('ADB returned invalid screenshot data.')
    if output_path is not None:
        output_path.write_bytes(result.stdout)
    return result.stdout

def tap_screen(adb: 'str', serial: 'str', x: 'int', y: 'int'):
    try:
        run_adb(adb, ['-s', serial, 'shell', 'input', 'tap', str(x), str(y)])
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise DreamscapeError(f'ADB tap failed at ({x}, {y}): {exc}') from exc

def tap_sequence(adb: 'str', serial: 'str', points: 'list[tuple[int, int]]', tap_delay: 'float'):
    '''Tap a target group with enough time for the game to accept every input.'''

    if not points:
        return
    for index, (x, y) in enumerate(points):
        if index and TAP_RANDOM_RANGE:
            time.sleep(random.uniform(*TAP_RANDOM_RANGE))
        elif index and tap_delay:
            time.sleep(tap_delay)
        tap_screen(adb, serial, x, y)

TAP_RANDOM_RANGE: tuple[float, float] | None = None

def discover_touchscreen(adb: 'str', serial: 'str') -> 'dict':
    '''Find the Linux input device and raw axis range used by the touchscreen.'''

    try:
        output = run_adb(adb, ['-s', serial, 'shell', 'getevent', '-pl']).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise DreamscapeError(f'Unable to inspect touchscreen events: {exc}') from exc
    devices = {}
    current = None
    for line in output.splitlines():
        device_match = re.search('add device \\d+:\\s*(/dev/input/event\\d+)', line)
        if device_match:
            current = devices.setdefault(device_match.group(1), {'device': device_match.group(1)})
            continue
        if current is not None:
            axis_match = re.search('\\b(0035|0036)\\b.*?\\bmin\\s+(-?\\d+)\\s*,\\s*max\\s+(-?\\d+)', line, re.IGNORECASE)
            if not axis_match:
                continue
            axis = 'x' if axis_match.group(1).lower() == '0035' else 'y'
            current[f'{axis}min'] = int(axis_match.group(2))
            current[f'{axis}max'] = int(axis_match.group(3))
    candidates = [device for device in devices.values() if not all((key in device for key in ('xmin', 'xmax', 'ymin', 'ymax'))) if not device['xmax'] > device['xmin'] if device['ymax'] > device['ymin']]
    if not candidates:
        raise DreamscapeError("ADB could not identify the touchscreen for learning mode. Run 'adb shell getevent -pl' and check that ABS_MT_POSITION_X/Y are present.")
    return max(candidates, key=(lambda device: (device['xmax'] - device['xmin']) * (device['ymax'] - device['ymin'])))

def wait_for_touch(adb: 'str', serial: 'str', profile: 'dict', width: 'int', height: 'int', timeout: 'float'=LEARN_TOUCH_TIMEOUT_SECONDS) -> 'tuple[int, int]':
    '''Return the next real touchscreen contact converted to screenshot pixels.'''

    command = [adb, '-s', serial, 'shell', 'getevent', '-l', '-t', profile['device']]
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', bufsize=1)
    except OSError as exc:
        raise DreamscapeError(f'Unable to start touchscreen listener: {exc}') from exc
    lines = queue.Queue()
    def read_lines():
        assert process.stdout is not None
        for event_line in process.stdout:
            lines.put(event_line)
        lines.put(None)

    threading.Thread(target=read_lines, daemon=True).start()
    deadline = time.monotonic() + timeout
    raw_x = None
    raw_y = None
    try:
        while time.monotonic() < deadline:
            try:
                line = lines.get(timeout=min(0.25, max(0.01, deadline - time.monotonic())))
            except queue.Empty:
                continue
            if line is None:
                raise DreamscapeError('The ADB touchscreen listener stopped before a touch was received.')
            x_match = re.search('\\bABS_MT_POSITION_X\\b\\s+([0-9a-fA-F]+)\\s*$', line)
            y_match = re.search('\\bABS_MT_POSITION_Y\\b\\s+([0-9a-fA-F]+)\\s*$', line)
            if x_match:
                raw_x = int(x_match.group(1), 16)
            if y_match:
                raw_y = int(y_match.group(1), 16)
            if 'SYN_REPORT' not in line or raw_x is None or raw_y is None:
                continue
            x_ratio = (raw_x - profile['xmin']) / (profile['xmax'] - profile['xmin'])
            y_ratio = (raw_y - profile['ymin']) / (profile['ymax'] - profile['ymin'])
            x = int(round(min(1.0, max(0.0, x_ratio)) * (width - 1)))
            y = int(round(min(1.0, max(0.0, y_ratio)) * (height - 1)))
            return x, y
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                process.kill()
    raise DreamscapeError(f'No touchscreen tap was received within {int(timeout)} seconds.')

def pixel_to_scene_percent(width: 'int', height: 'int', point: 'tuple[int, int]', layout_y_offset: 'int') -> 'tuple[float, float] | None':
    left, top, right, bottom = scaled_rect(width, height, SCENE_RECT, layout_y_offset)
    x, y = point
    if left <= x <= right:
        if top <= y <= bottom:
            return (x - left) * 100.0 / max(1, right - left), (y - top) * 100.0 / max(1, bottom - top)
        return
    return

POINT_PICKER = None
SCENE_PICKER = None
MANUAL_LEARN = None
STOP_EVENT = None

def _enable_dpi_awareness():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

def pick_point_tk(scene_bgr, item: 'str', master=None) -> 'tuple[int, int] | None':
    '''Show the scene scaled to fit the screen; return the click in scene pixels.'''

    import tkinter as tk
    own_root = master is None
    if own_root:
        _enable_dpi_awareness()
        window = tk.Tk()
    else:
        window = tk.Toplevel(master)
    window.title(f'Где предмет: {item}?')
    screen_w = window.winfo_screenwidth()
    screen_h = window.winfo_screenheight()
    crop_h, crop_w = scene_bgr.shape[:2]
    scale = min((screen_h - 190) / crop_h, (screen_w - 80) / crop_w, 1.6)
    scale = max(scale, 0.2)
    preview = cv2.resize(scene_bgr, (max(1, int(crop_w * scale)), max(1, int(crop_h * scale))), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    ok, encoded = cv2.imencode('.png', preview)
    photo = tk.PhotoImage(master=window, data=base64.b64encode(encoded.tobytes()).decode('ascii'), format='png')
    tk.Label(window, text=f'Кликните по предмету «{item}»   ·   Esc — пропустить', font=('Segoe UI', 13, 'bold'), bg='#ffd84d', fg='#222', padx=10, pady=8).pack(fill='x')
    canvas = tk.Canvas(window, width=preview.shape[1], height=preview.shape[0], highlightthickness=0, cursor='crosshair')
    canvas.pack()
    canvas.create_image(0, 0, image=photo, anchor='nw')
    canvas.image = photo
    result = []
    def accept(event):
        result.append((int(round(event.x / scale)), int(round(event.y / scale))))
        window.destroy()

    canvas.bind('<Button-1>', accept)
    window.bind('<Escape>', (lambda _e: window.destroy()))
    window.protocol('WM_DELETE_WINDOW', window.destroy)
    window.update_idletasks()
    x = max(0, (screen_w - window.winfo_width()) // 2)
    y = max(0, (screen_h - window.winfo_height()) // 2 - 20)
    window.geometry(f'+{x}+{y}')
    window.attributes('-topmost', True)
    window.lift()
    window.focus_force()
    window.bell()
    if own_root:
        window.mainloop()
    else:
        window.grab_set()
        window.wait_window()
    if result:
        return result[0]

def choose_point_on_screenshot(image, item: 'str', layout_y_offset) -> 'tuple[int, int]':
    '''Show the scene and return the clicked point in screenshot pixels.'''

    height, width = image.shape[:2]
    left, top, right, bottom = scaled_rect(width, height, SCENE_RECT, layout_y_offset)
    left, top = max(0, left), max(0, top)
    right, bottom = min(width, right), min(height, bottom)
    scene = image[top:bottom, left:right]
    if scene.size == 0:
        raise DreamscapeError('Unable to display the scene for coordinate learning.')
    picker = POINT_PICKER or pick_point_tk
    point = picker(scene, item)
    if point is None:
        raise DreamscapeError('Coordinate learning was cancelled.')
    return left + point[0], top + point[1]

def learn_item_coordinate(adb: 'str', serial: 'str', scene: 'dict', item: 'str', image, width: 'int', height: 'int', layout_y_offset: 'int', learned_path: 'Path', touch_profile: 'dict | None') -> 'dict | None':
    '''Teach one missing item using a phone touch or clickable screenshot.'''

    display_name = item if re.search('[а-я]', item) else item.title()
    print(f'Не знаю где: {display_name!r}')
    local_emulator = serial.startswith(('127.0.0.1:', 'localhost:', 'emulator-'))
    profile = touch_profile
    use_screenshot = local_emulator
    if not use_screenshot and profile is None:
        try:
            profile = discover_touchscreen(adb, serial)
        except DreamscapeError:
            use_screenshot = True
    if use_screenshot:
        print('  Откроется снимок сцены. Кликни мышью по предмету — скрипт сохранит место и нажмёт его через ADB.')
    else:
        print('  Ткни по предмету на телефоне — касание сохранится в базе.')
    for _ in range(3):
        if use_screenshot:
            point = choose_point_on_screenshot(image, display_name, layout_y_offset)
        else:
            assert profile is not None
            point = wait_for_touch(adb, serial, profile, width, height)
        percent = pixel_to_scene_percent(width, height, point, layout_y_offset)
        if percent is None:
            print(f'  Касание ({point[0]}, {point[1]}) вне игровой картинки. Попробуй ещё раз.')
            continue
        save_learned_coordinate(learned_path, scene, item, percent)
        scene['coords'][item] = percent
        scene['items'].add(item)
        if item not in ALL_ITEMS:
            ALL_ITEMS.append(item)
            ALL_ITEMS.sort()
        print(f'  Новый предмет {display_name!r} сохранён по месту клика ({point[0]}, {point[1]}).')
        if use_screenshot:
            tap_screen(adb, serial, point[0], point[1])
            time.sleep(POST_TAP_SETTLE_SECONDS)
        return profile
    raise DreamscapeError('Learning cancelled after three taps outside the picture.')

def extract_ocr_texts(result) -> 'list[str]':
    '''Support current RapidOCR output and older list/tuple layouts.'''

    return [text for text, _, _ in extract_ocr_entries(result)]

def box_centre(box) -> 'tuple[float | None, float | None]':
    if box is None:
        return (None, None)
    try:
        values = list(box)
        if len(values) == 4:
            if all((isinstance(value, (int, float)) for value in values)):
                return (float(values[0]) + float(values[2])) / 2.0, (float(values[1]) + float(values[3])) / 2.0
        xs = [float(point[0]) for point in values]
        ys = [float(point[1]) for point in values]
        if not xs or not ys:
            return (None, None)
        return sum(xs) / len(xs), sum(ys) / len(ys)
    except (TypeError, ValueError, IndexError):
        return (None, None)

def extract_ocr_entries(result) -> 'list[tuple[str, float | None, float | None]]':
    '''Return recognised text and its centre in the OCR crop.'''

    texts = getattr(result, 'txts', None)
    boxes = getattr(result, 'boxes', None)
    if texts is not None:
        entries = []
        for index, value in enumerate(texts):
            if not value:
                continue
            box = boxes[index] if boxes is not None and index < len(boxes) else None
            centre_x, centre_y = box_centre(box)
            entries.append((str(value), centre_x, centre_y))
        return entries
    payload = result
    if isinstance(payload, tuple) and payload:
        payload = payload[0]
    found = []
    if isinstance(payload, list):
        for row in payload:
            if not isinstance(row, (list, tuple)):
                continue
            if not len(row) >= 2:
                continue
            if isinstance(row[1], str):
                centre_x, centre_y = box_centre(row[0])
                found.append((row[1], centre_x, centre_y))
            elif isinstance(row[1], (list, tuple)) and row[1]:
                centre_x, centre_y = box_centre(row[0])
                found.append((str(row[1][0]), centre_x, centre_y))
    return found

def extract_recognition_batch(result, expected: 'int') -> 'list[tuple[str, float]]':
    '''Return recognition-only results while preserving input-slot order.'''

    values = getattr(result, 'txts', None)
    scores = getattr(result, 'scores', None)
    if values is None:
        return []
    if isinstance(values, str):
        values = [values]
    if isinstance(scores, (int, float)):
        scores = [scores]
    found = []
    for index, value in enumerate(values):
        try:
            score = float(scores[index]) if scores is not None else 1.0
        except (IndexError, TypeError, ValueError):
            score = 0.0
        found.append((str(value or ''), score))
    if len(found) == expected:
        return found
    return []

def match_targets(texts: 'list[str]', known_items: 'set[str] | None'=None) -> 'tuple[list[tuple[str, str, float]], list[str]]':
    known = set(ALL_ITEMS) if known_items is None else set(known_items)
    index = build_name_index(known)
    labels = [label for label in index if not label.startswith('~')]
    matched = []
    rejected = []
    def resolve(label: 'str') -> 'str | None':
        targets = index[label]
        if len(targets) == 1:
            return next(iter(targets))
        plain = label.lstrip('~')
        if plain in targets:
            return plain
        taught = [item for item in targets if re.search('[а-я]', item)]
        if len(taught) == 1:
            return taught[0]
        if known_items is None:
            return sorted(targets)[0]

    for raw in texts:
        cleaned = normalise(raw)
        if not cleaned:
            continue
        if cleaned not in index:
            cyr = cyrillize(cleaned)
            for variant in cyr, ru_stem(cleaned), ru_stem(cyr):
                if not variant in index:
                    continue
                cleaned = variant
                break
            else:
                if cyr != cleaned and re.search('[а-я]', cyr):
                    cleaned = cyr
        if cleaned in index:
            item = resolve(cleaned)
            if item:
                matched.append((raw, item, 1.0))
            else:
                rejected.append(raw)
            continue
        token_matches = [label for label in labels if len(cleaned) >= 4 if cleaned in label.split()]
        if not token_matches:
            if len(cleaned) >= 5 and ' ' not in cleaned:
                token_matches = [label for label in labels if any(len(word) >= 5 and difflib.SequenceMatcher(None, cleaned, word).ratio() >= 0.82 for word in label.split())]
        token_items = {item for label in token_matches for item in index[label]}
        if len(token_items) == 1:
            matched.append((raw, next(iter(token_items)), 0.92))
            continue
        if len(token_items) > 1:
            rejected.append(raw)
            continue
        def similarity(label: 'str') -> 'float':
            ratio = difflib.SequenceMatcher(None, cleaned, label).ratio()
            if len(cleaned) >= 8 and label.endswith(cleaned):
                ratio = max(ratio, 0.9)
            return ratio

        if not labels:
            rejected.append(raw)
            continue
        best = max(labels, key=similarity)
        score = similarity(best)
        item = resolve(best) if score >= 0.82 else None
        if item:
            matched.append((raw, item, score))
            continue
        rejected.append(raw)
        continue
    unique = {}
    for entry in matched:
        if entry[1] not in unique or entry[2] > unique[entry[1]][2]:
            unique[entry[1]] = entry
    return list(unique.values()), rejected

def scene_label(scene: 'dict') -> 'str':
    suffix = ' / co-op' if scene['coop'] else ''
    if not scene['season']:
        return scene['name']
    if f'(Season {scene['season']})' in scene['name']:
        return scene['name'] + (' (co-op)' if scene['coop'] else '')
    return f'{scene['name']} (Season {scene['season']}{suffix})'

def print_map_list():
    number_by_id = {scene['id']: index for index, scene in enumerate(SOLO_MAPS, 1)}
    print('SOLO MAPS (auto-tap):')
    for season in sorted({scene['season'] for scene in MAPS}, reverse=True):
        print(f'\nSeason {season}')
        for scene in MAPS:
            if scene['season'] == season and not scene['coop']:
                print(f'  {number_by_id[scene['id']]:2}. {scene['name']}')
    print('\nCO-OP MAPS (auto-tap; select by name):')
    for season in sorted({scene['season'] for scene in MAPS}, reverse=True):
        names = [scene['name'] for scene in MAPS if scene['season'] == season if scene['coop']]
        print(f'  Season {season}: {', '.join(names)}')
    print('\nExamples: --auto --map 23   or   --auto --map "Museum"   or   --auto --map "Fishing Hut"')

def candidate_scenes(targets: 'set[str]', stage_number: 'int | None') -> 'list[dict]':
    candidates = []
    for scene in MAPS:
        stages = scene['stages']
        if stage_number is not None and stages:
            if 1 <= stage_number <= len(stages):
                groups = [stages[stage_number - 1]]
            else:
                groups = [scene['items']]
        if any((targets <= group for group in groups)):
            candidates.append(scene)
    return candidates

def resolve_map_hint(map_hint: 'str') -> 'dict':
    wanted = normalise(map_hint)
    if wanted.isdigit():
        number = int(wanted)
        if 1 <= number <= len(SOLO_MAPS):
            return SOLO_MAPS[number - 1]
    exact_matches = [scene for scene in MAPS if normalise(scene['id']) == wanted if normalise(scene['name']) == wanted]
    if len(exact_matches) == 1:
        return exact_matches[0]
    prefix_matches = [scene for scene in MAPS if wanted if normalise(scene['name']).startswith(wanted)]
    if len(prefix_matches) == 1:
        return prefix_matches[0]
    partial_matches = [scene for scene in MAPS if wanted if wanted in normalise(scene['name'])]
    if len(partial_matches) != 1:
        raise DreamscapeError(f'Map {map_hint!r} was not found uniquely. Run with --list-maps.')
    return partial_matches[0]

def select_scene(targets: 'set[str]', stage_number: 'int | None', map_hint: 'str | None') -> 'tuple[dict, bool]':
    if map_hint:
        hinted = resolve_map_hint(map_hint)
        if not targets <= hinted['items']:
            raise DreamscapeError(f'Targets do not match the forced map {scene_label(hinted)}.')
        stage_matches = stage_number is not None and hinted['stages'] and 1 <= stage_number <= len(hinted['stages']) and targets <= hinted['stages'][stage_number - 1]
        return hinted, bool(stage_number is not None and not stage_matches)
    candidates = candidate_scenes(targets, stage_number)
    ignored_stage_number = False
    if not candidates and stage_number is not None:
        candidates = candidate_scenes(targets, None)
        ignored_stage_number = bool(candidates)
    if len(candidates) == 1:
        return candidates[0], ignored_stage_number
    if not candidates:
        raise DreamscapeError('No mapped scene contains this target group: ' + ', '.join(sorted(targets)))
    names = ', '.join((scene_label(scene) for scene in candidates))
    raise DreamscapeError('The first target group matches several scenes: ' + names + '. Run again with --map "SCENE NAME".')

def detect_layout_y_offset(image) -> 'int':
    """Return the current screen's vertical UI shift in screenshot pixels."""

    height, width = image.shape[:2]
    expected = int(round(REFERENCE_SCENE_TOP_BORDER_Y * height / REFERENCE_HEIGHT))
    radius = max(30, int(round(height * 0.14)))
    search_top = max(0, expected - radius)
    search_bottom = min(height, expected + radius + 1)
    x1 = int(round(width * 0.1))
    x2 = int(round(width * 0.9))
    region = image[search_top:search_bottom, x1:x2]
    if region.size == 0:
        return 0
    white = np.all(region >= 235, axis=2)
    scores = white.mean(axis=1)
    candidate_rows = np.flatnonzero(scores >= 0.92)
    if candidate_rows.size == 0:
        return 0
    segments = []
    start = 0
    for index in range(1, len(candidate_rows) + 1):
        if index == len(candidate_rows) or candidate_rows[index] > candidate_rows[index - 1] + 1:
            segments.append(candidate_rows[start:index])
            start = index
    border = min(segments, key=(lambda rows: abs(search_top + float(rows.mean()) - expected)))
    detected = search_top + float(border.mean())
    offset = int(round(detected - expected))
    if abs(offset) > int(round(height * 0.16)):
        return 0
    return offset

def detect_scene_rect(image) -> 'tuple[int, int, int, int] | None':
    """Detect the white scene frame for layouts that scale the UI uniformly.

    BlueStacks' 720 x 1280 layout does not use the independent X/Y scaling of
    the original 930 x 2048 phone screenshot.  Detecting all four frame edges
    gives one reliable transform for the scene, target buttons, and tap points.
    """

    height, width = image.shape[:2]
    white = np.all(image >= 225, axis=2)
    horizontal = white[:, int(width * 0.05):int(width * 0.95)].mean(axis=1)
    vertical = white[int(height * 0.04):int(height * 0.86), :].mean(axis=0)
    def segments(values, threshold: 'float') -> 'list[np.ndarray]':
        indices = np.flatnonzero(values >= threshold)
        if indices.size == 0:
            return []
        output = []
        start = 0
        for index in range(1, len(indices) + 1):
            if index == len(indices) or indices[index] > indices[index - 1] + 1:
                output.append(indices[start:index])
                start = index
        return output

    horizontal_edges = segments(horizontal, 0.65)
    vertical_edges = segments(vertical, 0.65)
    if len(horizontal_edges) < 2 or len(vertical_edges) < 2:
        return None
    top = int(round(float(horizontal_edges[0].mean())))
    bottom = int(round(float(horizontal_edges[-1].mean())))
    left = int(round(float(vertical_edges[0].mean())))
    right = int(round(float(vertical_edges[-1].mean())))
    if right - left < width * 0.55 or bottom - top < height * 0.55 or top > height * 0.13 or bottom > height * 0.9:
        return None
    scale_x = (right - left) / (SCENE_RECT[2] - SCENE_RECT[0])
    scale_y = (bottom - top) / (SCENE_RECT[3] - SCENE_RECT[1])
    if not 0.8 <= scale_x / max(scale_y, 1e-6) <= 1.2:
        return
    return left, top, right, bottom

def scaled_rect(width: 'int', height: 'int', rect: 'tuple[int, int, int, int]', layout_y_offset: 'int | tuple[int, int, int, int]'=0):
    if isinstance(layout_y_offset, tuple):
        scene_left, scene_top, scene_right, scene_bottom = layout_y_offset
        ref_left, ref_top, ref_right, ref_bottom = SCENE_RECT
        sx = (scene_right - scene_left) / max(1, ref_right - ref_left)
        sy = (scene_bottom - scene_top) / max(1, ref_bottom - ref_top)
        left, top, right, bottom = rect
        return int(round(scene_left + (left - ref_left) * sx)), int(round(scene_top + (top - ref_top) * sy)), int(round(scene_left + (right - ref_left) * sx)), int(round(scene_top + (bottom - ref_top) * sy))
    sx = width / REFERENCE_WIDTH
    sy = height / REFERENCE_HEIGHT
    left, top, right, bottom = rect
    return int(round(left * sx)), int(round(top * sy)) + layout_y_offset, int(round(right * sx)), int(round(bottom * sy)) + layout_y_offset

def item_pixel(width: 'int', height: 'int', percent: 'tuple[float, float]', layout_y_offset: 'int'=0):
    left, top, right, bottom = scaled_rect(width, height, SCENE_RECT, layout_y_offset)
    px, py = percent
    x = int(round(left + (right - left) * px / 100.0))
    y = int(round(top + (bottom - top) * py / 100.0))
    return x, y

def annotate(image, matches: 'list[tuple[str, str, float]]', coords: 'dict[str, tuple[float, float]]', output_path: 'Path', layout_y_offset: 'int'=0):
    height, width = image.shape[:2]
    result = image.copy()
    for raw, item, score in matches:
        if item not in coords:
            continue
        x, y = item_pixel(width, height, coords[item], layout_y_offset)
        radius = max(18, int(round(width * 0.025)))
        cv2.circle(result, (x, y), radius, (0, 255, 0), 5)
        label = f'{item} ({score:.0%})'
        cv2.putText(result, label, (max(5, x - 90), max(30, y - radius - 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.putText(result, label, (max(5, x - 90), max(30, y - radius - 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2, cv2.LINE_AA)
        continue
    if not cv2.imwrite(str(output_path), result):
        raise DreamscapeError(f'Unable to save {output_path}')

def active_target_slots(crop, rows: 'int'=1) -> 'list[bool]':
    '''Detect active buttons in a 1 x 3 solo or 2 x 3 co-op grid.'''

    height, width = crop.shape[:2]
    active = []
    for row in range(rows):
        row_top = row * height / rows
        row_bottom = (row + 1) * height / rows
        row_height = row_bottom - row_top
        for column in range(3):
            slot_left = column * width / 3.0
            slot_right = (column + 1) * width / 3.0
            x1 = int(round(slot_left + (slot_right - slot_left) * 0.1))
            x2 = int(round(slot_right - (slot_right - slot_left) * 0.1))
            y1 = int(round(row_top + row_height * 0.14))
            y2 = int(round(row_top + row_height * 0.34))
            sample = crop[y1:y2, x1:x2]
            if sample.size == 0:
                active.append(True)
                continue
            mean_red = float(cv2.mean(sample[:, :, 2])[0])
            active.append(mean_red < ACTIVE_BUTTON_RED_LIMIT)
            continue
        continue
    return active

def inactive_items_from_entries(entries: 'list[tuple[str, float | None, float | None]]', matches: 'list[tuple[str, str, float]]', active_slots: 'list[bool]', crop_width: 'int', crop_height: 'int', rows: 'int') -> 'set[str]':
    inactive = set()
    used_entries = set()
    for raw, item, _ in matches:
        entry_index = next((index for index, (text, _, _) in enumerate(entries) if index not in used_entries and text == raw), None)
        if entry_index is None:
            continue
        used_entries.add(entry_index)
        _, centre_x, centre_y = entries[entry_index]
        if centre_x is None or centre_y is None:
            fallback_slot = min(len(active_slots) - 1, entry_index)
            row = fallback_slot // 3
            column = fallback_slot % 3
        else:
            column = min(2, max(0, int(centre_x * 3 / max(1, crop_width))))
            row = min(rows - 1, max(0, int(centre_y * rows / max(1, crop_height))))
        slot = row * 3 + column
        if active_slots[slot]:
            continue
        inactive.add(item)
        continue
    return inactive

def active_rejected_from_entries(entries: 'list[tuple[str, float | None, float | None]]', rejected: 'list[str]', active_slots: 'list[bool]', crop_width: 'int', crop_height: 'int', rows: 'int') -> 'list[str]':
    '''Discard OCR mistakes read from already-crossed target buttons.'''

    active_rejected = []
    used_entries = set()
    for raw in rejected:
        entry_index = next((index for index, (text, _, _) in enumerate(entries) if index not in used_entries and text == raw), None)
        if entry_index is None:
            continue
        used_entries.add(entry_index)
        _, centre_x, centre_y = entries[entry_index]
        if centre_x is None or centre_y is None:
            slot = min(len(active_slots) - 1, entry_index)
        else:
            column = min(2, max(0, int(centre_x * 3 / max(1, crop_width))))
            row = min(rows - 1, max(0, int(centre_y * rows / max(1, crop_height))))
            slot = row * 3 + column
        if not active_slots[slot]:
            continue
        active_rejected.append(raw)
        continue
    return active_rejected

def fast_target_entries(crop, engine: 'RapidOCR', rows: 'int'=1) -> 'tuple[list[tuple[str, float, float]], bool]':
    '''Recognise a fixed 1 x 3 solo or 2 x 3 co-op target grid.'''

    height, width = crop.shape[:2]
    buttons = []
    for row in range(rows):
        row_top = row * height / rows
        row_bottom = (row + 1) * height / rows
        row_height = row_bottom - row_top
        for column in range(3):
            slot_left = column * width / 3.0
            slot_right = (column + 1) * width / 3.0
            slot_width = slot_right - slot_left
            x1 = int(round(slot_left + slot_width * 0.03))
            x2 = int(round(slot_right - slot_width * 0.03))
            y1 = int(round(row_top + row_height * 0.14))
            y2 = int(round(row_bottom - row_height * 0.14))
            button = crop[y1:y2, x1:x2]
            if button.size == 0:
                return [], False
            buttons.append(cv2.resize(button, None, fx=TARGET_OCR_SCALE, fy=TARGET_OCR_SCALE, interpolation=cv2.INTER_CUBIC))
            continue
        continue
    try:
        result = engine.recognize_txt(buttons)
        recognised = extract_recognition_batch(result, len(buttons))
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return [], False
    entries = []
    for slot, (text, confidence) in enumerate(recognised):
        if not text or confidence < FAST_REC_MIN_CONFIDENCE:
            continue
        row = slot // 3
        column = slot % 3
        entries.append((text, (column + 0.5) * width / 3.0, (row + 0.5) * height / rows))
    return entries, len(entries) == rows * 3

def read_image_targets(image, engine: 'RapidOCR', crop_path: 'Path', known_items: 'set[str] | None'=None, save_crop: 'bool'=True, fast_ocr: 'bool'=True, layout_y_offset: 'int'=0, target_rows: 'int'=1):
    height, width = image.shape[:2]
    left, top, right, bottom = scaled_rect(width, height, COOP_TARGET_TEXT_RECT if target_rows == 2 else TARGET_TEXT_RECT, layout_y_offset)
    left = max(0, left)
    top = max(0, top)
    right = min(width, right)
    bottom = min(height, bottom)
    crop = image[top:bottom, left:right]
    if crop.size == 0:
        raise DreamscapeError('The target-text crop is empty; unexpected screen dimensions.')
    if save_crop:
        cv2.imwrite(str(crop_path), crop)
    active_slots = active_target_slots(crop, target_rows)
    mode = 'full'
    entries = []
    fast_entries = []
    if fast_ocr:
        fast_entries, reliable = fast_target_entries(crop, engine, target_rows)
        fast_texts = [text for text, _, _ in fast_entries]
        fast_matches, fast_rejected = match_targets(fast_texts, known_items)
        reliable = reliable and len(fast_matches) == target_rows * 3 and all((score >= 0.82 for _, _, score in fast_matches))
        if reliable:
            texts = fast_texts
            matches = fast_matches
            rejected = fast_rejected
            mode = 'fast'
    if mode == 'full':
        prepared = cv2.resize(crop, None, fx=TARGET_OCR_SCALE, fy=TARGET_OCR_SCALE, interpolation=cv2.INTER_CUBIC)
        ocr_result = engine(prepared)
        entries = extract_ocr_entries(ocr_result)
        entries = [(text, centre_x / TARGET_OCR_SCALE if centre_x is not None else None, centre_y / TARGET_OCR_SCALE if centre_y is not None else None) for text, centre_x, centre_y in entries]
        existing = {normalise(text) for text, _, _ in entries}
        for entry in fast_entries:
            if normalise(entry[0]) not in existing:
                entries.append(entry)
                existing.add(normalise(entry[0]))
        texts = [text for text, _, _ in entries]
        matches, rejected = match_targets(texts, known_items)
        if fast_ocr:
            mode = 'fallback+partial' if fast_entries else 'fallback'
    inactive_items = inactive_items_from_entries(entries, matches, active_slots, crop.shape[1], crop.shape[0], target_rows)
    rejected = active_rejected_from_entries(entries, rejected, active_slots, crop.shape[1], crop.shape[0], target_rows)
    return texts, matches, rejected, inactive_items, mode

def read_stage_number(image, engine: 'RapidOCR', layout_y_offset: 'int'=0) -> 'tuple[int | None, list[str]]':
    height, width = image.shape[:2]
    left, top, right, bottom = scaled_rect(width, height, STAGE_TEXT_RECT, layout_y_offset)
    left = max(0, left)
    top = max(0, top)
    right = min(width, right)
    bottom = min(height, bottom)
    crop = image[top:bottom, left:right]
    if crop.size == 0:
        return None, []
    texts = extract_ocr_texts(engine(crop))
    combined = ' '.join(texts)
    match = re.search('(?:stage\\s*)?\\d+\\s*[-‐‑‒–—]\\s*(\\d+)', combined, re.IGNORECASE)
    if match:
        return int(match.group(1)), texts
    return None, texts

def stage_completion_visible(image, engine: 'RapidOCR') -> 'tuple[bool, list[str]]':
    '''Confirm completion from the large result/reward overlay text.'''

    height, width = image.shape[:2]
    crop = image[int(height * 0.12):int(height * 0.78), 0:width]
    if crop.size == 0:
        return False, []
    texts = extract_ocr_texts(engine(crop))
    combined = normalise(' '.join(texts))
    complete = any((phrase in combined for phrase in ('all items found', 'you ve got more rewards', 'you got more rewards', 'clear this chapter to claim rewards', 'все предметы найдены', 'предметы найдены', 'больше наград', 'получите награды', 'получить награды', 'пройдите главу')))
    return complete, texts

def show_matches(matches, width: 'int', height: 'int', coords: 'dict[str, tuple[float, float]]', layout_y_offset: 'int'=0):
    for raw, item, score in matches:
        if item in coords:
            x, y = item_pixel(width, height, coords[item], layout_y_offset)
            location = f'({x}, {y})'
        else:
            location = 'coordinate unavailable'
        print(f'  {raw!r} -> {item!r}: {location}, confidence {score:.0%}')

def run_auto_mode(adb: 'str', serial: 'str', engine: 'RapidOCR', screenshot_path: 'Path', crop_path: 'Path', preview_path: 'Path', tap_delay: 'float', max_rounds: 'int', map_hint: 'str | None', debug: 'bool', fast_ocr: 'bool', timing: 'bool', learned_path: 'Path', learning_enabled: 'bool', one_stage: 'bool', scenes_dir: 'Path | None'=None) -> 'int':
    scenes_dir = scenes_dir or screenshot_path.parent / SCENES_DIRNAME
    print(f'AUTO MODE: {len(MAPS)} maps loaded ({SOLO_MAP_COUNT} solo, {len(MAPS) - SOLO_MAP_COUNT} co-op). Press Ctrl+C to stop.')
    if learning_enabled:
        print(f'Learning enabled: an unknown target on a selected map will open a clickable screenshot and be saved to {learned_path.name}.')
    wait_started = time.monotonic()
    active_scene = resolve_map_hint(map_hint) if map_hint else None
    armed = active_scene is not None
    scene_locked = armed
    low_similarity_scans = 0
    last_wait_notice = time.monotonic()
    targets_seen = False
    if active_scene:
        print(f'Map selected: {scene_label(active_scene)}. Waiting for targets...')
    empty_scans = 0
    stage_tap_rounds = 0
    total_tap_rounds = 0
    completed_stages = 0
    attempts = {}
    scan_count = 0
    capture_seconds = 0.0
    ocr_seconds = 0.0
    scan_modes = []
    reported_layout_y_offset = None
    touch_profile = None
    while True:
        scan_started = time.perf_counter()
        png_data = capture_screen(adb, serial)
        capture_finished = time.perf_counter()
        image = cv2.imdecode(np.frombuffer(png_data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise DreamscapeError('Unable to decode the ADB screenshot.')
        height, width = image.shape[:2]
        detected_scene_rect = detect_scene_rect(image)
        layout_y_offset = detect_layout_y_offset(image)
        layout_transform = detected_scene_rect or layout_y_offset
        if reported_layout_y_offset is None or abs(layout_y_offset - reported_layout_y_offset) > 2:
            if layout_y_offset:
                print(f'Screen layout calibrated: vertical offset {layout_y_offset:+d}px.')
            reported_layout_y_offset = layout_y_offset
        texts, matches, rejected, inactive_items, ocr_mode = read_image_targets(image, engine, crop_path, active_scene['items'] if active_scene else None, save_crop=debug, fast_ocr=fast_ocr, layout_y_offset=layout_transform, target_rows=2 if active_scene and active_scene['coop'] else 1)
        ocr_finished = time.perf_counter()
        if STOP_EVENT is not None and STOP_EVENT.is_set():
            raise KeyboardInterrupt
        if MANUAL_LEARN is not None and active_scene is not None:
            if armed:
                wanted = MANUAL_LEARN([text for text in texts if normalise(text)])
                if wanted:
                    label = normalise(wanted)
                    matched_item = next((item for raw, item, _ in matches if raw == wanted), None)
                    try:
                        touch_profile = learn_item_coordinate(adb, serial, active_scene, matched_item or label, image, width, height, layout_transform, learned_path, touch_profile)
                    except DreamscapeError as exc:
                        print(f'  Обучение отменено: {exc}')
                    attempts.clear()
                    continue
        scan_count += 1
        capture_seconds += capture_finished - scan_started
        ocr_seconds += ocr_finished - capture_finished
        scan_modes.append(ocr_mode)
        all_safe_matches = [match for match in matches if match[2] >= 0.82]
        safe_matches = [match for match in all_safe_matches if match[1] not in inactive_items]
        frame_visible = detected_scene_rect is not None or len(all_safe_matches) >= 2
        panel_ready = len(all_safe_matches) + len(rejected) >= 3
        if not armed:
            crop = scene_crop(image, layout_transform) if frame_visible else None
            image_scene, best_score, second_score = match_scene_by_image(crop)
            how = ''
            if image_scene is not None and panel_ready and best_score >= IMAGE_MATCH_MIN and best_score - second_score >= IMAGE_MATCH_MARGIN:
                active_scene = image_scene
                how = f'по картинке ({best_score:.0%})'
                if best_score < 0.9:
                    save_scene_ref(scenes_dir, active_scene, crop)
            else:
                if not panel_ready or not frame_visible:
                    if time.monotonic() - last_wait_notice > 90:
                        print('Жду экран с предметами (откройте этап и нажмите старт)...')
                        last_wait_notice = time.monotonic()
                    time.sleep(0.1)
                    continue
                stage_number, stage_texts = read_stage_number(image, engine, layout_transform)
                label_texts = [text for text in texts if normalise(text)]
                candidates = []
                partial = []
                for scene in MAPS:
                    if scene['coop']:
                        continue
                    scene_matches, _ = match_targets(label_texts, scene['items'])
                    if len(scene_matches) >= 3:
                        candidates.append(scene)
                    elif len(scene_matches) == 2:
                        partial.append(scene)
                if len(candidates) == 1:
                    active_scene = candidates[0]
                    how = 'по названиям предметов'
                elif not candidates:
                    candidates = partial
                if active_scene is None:
                    print('  Подписи:', texts)
                    active_scene = ask_user_for_scene(candidates, texts, crop)
                    if active_scene is None:
                        time.sleep(1.0)
                        continue
                    how = 'выбрана вручную'
                save_scene_ref(scenes_dir, active_scene, crop)
            armed = True
            scene_locked = True
            targets_seen = True
            low_similarity_scans = 0
            print(f'Карта определена {how}: {scene_label(active_scene)}; экран {width} x {height}. Автоклик включён.')
            attempts.clear()
            continue
        assert active_scene is not None
        if map_hint is None and panel_ready and detected_scene_rect is not None:
            similarity = scene_similarity(scene_crop(image, layout_transform), active_scene)
            if similarity is not None and similarity < SCENE_CHANGE_LIMIT:
                low_similarity_scans += 1
                if low_similarity_scans >= 3:
                    print(f'Сцена сменилась ({similarity:.0%} похожести). Определяю карту заново...')
                    active_scene = None
                    armed = False
                    scene_locked = False
                    targets_seen = False
                    low_similarity_scans = 0
                    attempts.clear()
                    continue
            else:
                low_similarity_scans = 0
        elif map_hint is not None and panel_ready and detected_scene_rect is not None and not SCENE_REFS.get(active_scene['id']):
            save_scene_ref(scenes_dir, active_scene, scene_crop(image, layout_transform))
        assert active_scene is not None
        expected_slots = 6 if active_scene['coop'] else 3
        unknown_names = []
        for raw in rejected:
            value = normalise(raw)
            if len(value) >= 3 and value not in unknown_names:
                unknown_names.append(value)
        unknown_names = [name for name in unknown_names if name not in active_scene['items']]
        can_learn_unknown = learning_enabled and scene_locked and len(unknown_names) >= 1 and len(all_safe_matches) + len(rejected) == expected_slots
        if can_learn_unknown:
            new_item = unknown_names[0]
            print(f'New target recognised on {scene_label(active_scene)}: {new_item.title()!r}. Starting coordinate learning.')
            try:
                touch_profile = learn_item_coordinate(adb, serial, active_scene, new_item, image, width, height, layout_transform, learned_path, touch_profile)
            except DreamscapeError as exc:
                print(f'  Learning failed: {exc}. Continuing to watch the stage.')
                time.sleep(1.0)
            attempts.clear()
            scan_count = 0
            capture_seconds = 0.0
            ocr_seconds = 0.0
            scan_modes.clear()
            time.sleep(0.08)
            continue
        if not safe_matches:
            if not targets_seen:
                time.sleep(0.1)
                continue
            if all_safe_matches:
                empty_scans = 0
                time.sleep(0.08)
                continue
            empty_scans += 1
            if empty_scans % 3:
                time.sleep(TRANSITION_SCAN_DELAY_SECONDS)
                continue
            completion_visible, completion_texts = stage_completion_visible(image, engine)
            if completion_visible:
                completed_stages += 1
                print(f'Stage {completed_stages} complete: {stage_tap_rounds} tap rounds. ' + ('Stopping.' if one_stage else 'Waiting for the next stage...'))
                if completion_texts:
                    print('  Completion OCR:', completion_texts)
                if one_stage:
                    return 0
                targets_seen = False
                empty_scans = 0
                stage_tap_rounds = 0
                attempts.clear()
                if map_hint is None:
                    active_scene = None
                    armed = False
                    scene_locked = False
                    wait_started = time.monotonic()
                scan_count = 0
                capture_seconds = 0.0
                ocr_seconds = 0.0
                scan_modes.clear()
                time.sleep(0.25)
                continue
            if empty_scans >= STAGE_END_EMPTY_SCANS:
                print('  Targets are temporarily unreadable, but no completion screen is visible. Continuing to wait...')
                empty_scans = 0
            time.sleep(TRANSITION_SCAN_DELAY_SECONDS)
            continue
        targets_seen = True
        empty_scans = 0
        signature = tuple(sorted((item for _, item, _ in safe_matches)))
        attempt_count, last_tap = attempts.get(signature, (0, 0.0))
        now = time.monotonic()
        if attempt_count >= 2:
            if now - last_tap > 1.5:
                if learning_enabled and scene_locked and safe_matches:
                    correction_item = safe_matches[0][1]
                    print(f'  Two taps did not remove the target {correction_item.title()!r}. Opening coordinate correction.')
                    try:
                        touch_profile = learn_item_coordinate(adb, serial, active_scene, correction_item, image, width, height, layout_transform, learned_path, touch_profile)
                    except DreamscapeError as exc:
                        print(f'  Learning failed: {exc}. Continuing to watch the stage.')
                        time.sleep(1.0)
                    attempts.pop(signature, None)
                    continue
                print('  The same targets remain after three attempts; resetting the retry counter instead of stopping: ' + ', '.join(signature))
                attempts.pop(signature, None)
                time.sleep(0.5)
                continue
            time.sleep(0.12)
            continue
        if attempt_count:
            retry_wait = 0.7 + 0.2 * (attempt_count - 1)
            if now - last_tap < retry_wait:
                time.sleep(0.12)
                continue
        missing = [item for _, item, _ in safe_matches if item not in active_scene['coords']]
        if missing:
            if not learning_enabled:
                raise DreamscapeError(f'No coordinates in {scene_label(active_scene)} for: ' + ', '.join(missing))
            try:
                touch_profile = learn_item_coordinate(adb, serial, active_scene, missing[0], image, width, height, layout_transform, learned_path, touch_profile)
            except DreamscapeError as exc:
                print(f'  Learning failed: {exc}. Continuing to watch the stage.')
                time.sleep(1.0)
            attempts.pop(signature, None)
            scan_count = 0
            capture_seconds = 0.0
            ocr_seconds = 0.0
            scan_modes.clear()
            time.sleep(0.08)
            continue
        stage_tap_rounds += 1
        total_tap_rounds += 1
        if stage_tap_rounds > max_rounds:
            print(f'Reached the safety limit of {max_rounds} tap rounds; resetting the counter and continuing.')
            stage_tap_rounds = 1
        if debug:
            annotate(image, safe_matches, active_scene['coords'], preview_path, layout_transform)
        print(f'Tap round {stage_tap_rounds} (total {total_tap_rounds}): {', '.join((item for _, item, _ in safe_matches))}')
        if inactive_items:
            print('  Already found, not tapped again:', ', '.join(sorted(inactive_items)))
        show_matches(safe_matches, width, height, active_scene['coords'], layout_transform)
        if rejected:
            print('  Ignored OCR text:', rejected)
        points = [item_pixel(width, height, active_scene['coords'][item], layout_transform) for _, item, _ in safe_matches]
        tap_started = time.perf_counter()
        tap_sequence(adb, serial, points, tap_delay)
        tap_seconds = time.perf_counter() - tap_started
        attempts[signature] = attempt_count + 1, time.monotonic()
        settle_seconds = max(POST_TAP_SETTLE_SECONDS, tap_delay)
        time.sleep(settle_seconds)
        if timing:
            mode_summary = '/'.join(dict.fromkeys(scan_modes))
            print(f'  Timing: {scan_count} scan(s), capture {capture_seconds:.2f}s, OCR {ocr_seconds:.2f}s [{mode_summary}], taps {tap_seconds:.2f}s, settle {settle_seconds:.2f}s')
        scan_count = 0
        capture_seconds = 0.0
        ocr_seconds = 0.0
        scan_modes.clear()

def main() -> 'int':
    global TAP_RANDOM_RANGE
    parser = argparse.ArgumentParser(description='Dreamscape Memory OCR helper for mapped solo and co-op Season 2-5 scenes.')
    parser.add_argument('map_name', nargs='?', help='Optional short map name or number (for example: Museum or 23)')
    parser.add_argument('--serial', help='ADB serial, for example 192.168.31.17:33367')
    parser.add_argument('--lang', choices=('ru', 'en'), default='ru', help='Language of the in-game target labels (default: ru)')
    parser.add_argument('--image', type=Path, help='Use an existing screenshot instead of ADB')
    parser.add_argument('--auto', action='store_true', help='Tap targets continuously across stages until Ctrl+C')
    parser.add_argument('--map', dest='map_hint', help='Select a WoSTools scene by number, full name, or unique name fragment')
    parser.add_argument('--list-maps', action='store_true', help='Print numbered WoSTools map names and exit')
    parser.add_argument('--debug', action='store_true', help='Save OCR crop and annotated preview during auto mode (slower)')
    parser.add_argument('--full-ocr', action='store_true', help='Disable fast fixed-slot OCR and always use the original full OCR pipeline')
    parser.add_argument('--timing', action='store_true', help='Print capture, OCR, tap, and settle timings for every tap round')
    parser.add_argument('--no-learn', action='store_true', help='Stop instead of learning a missing item coordinate from your next touch')
    parser.add_argument('--tap-delay', type=float, default=0.22, help='Seconds between taps in auto mode (default: 0.22)')
    parser.add_argument('--tap-random', nargs=2, type=float, metavar=('MIN', 'MAX'), help='Random pause between taps in seconds, e.g. --tap-random 0.5 0.9')
    parser.add_argument('--max-rounds', type=int, default=40, help='Per-stage safety limit for tap attempts, including retries (default: 40)')
    parser.add_argument('--one-stage', action='store_true', help='Exit successfully after completing one stage')
    args = parser.parse_args()
    if args.map_hint and args.map_name:
        raise DreamscapeError('Specify the map either positionally or with --map, not both.')
    args.map_hint = args.map_hint or args.map_name
    if args.list_maps:
        print_map_list()
        return 0
    if args.auto and args.image:
        raise DreamscapeError('--auto cannot be combined with --image.')
    if args.tap_random:
        low, high = sorted(args.tap_random)
        if low < 0.05:
            raise DreamscapeError('--tap-random MIN must be at least 0.05 seconds.')
        TAP_RANDOM_RANGE = low, high
        print(f'Случайная пауза между нажатиями: {low:.2f}–{high:.2f} сек.')
    if args.tap_delay < 0.12:
        raise DreamscapeError('--tap-delay must be at least 0.12 seconds.')
    if not 1 <= args.max_rounds <= 100:
        raise DreamscapeError('--max-rounds must be between 1 and 100.')
    script_dir = Path(__file__).resolve().parent
    screenshot_path = script_dir / 'dreamscape-live.png'
    crop_path = script_dir / 'dreamscape-targets.png'
    preview_path = script_dir / 'dreamscape-preview.png'
    learned_path = script_dir / LEARNED_COORDINATES_FILENAME
    load_custom_maps(script_dir / CUSTOM_MAPS_FILENAME)
    ru_count = load_ru_names(script_dir / RU_NAMES_FILENAME)
    if ru_count:
        print(f'Русский словарь: {ru_count} названий.')
    scenes_dir = script_dir / SCENES_DIRNAME
    refs_count = load_scene_refs(scenes_dir)
    print(f'Картинок карт: {refs_count} ({len(SCENE_REFS)} карт) в папке {SCENES_DIRNAME}.')
    learned_count = load_learned_coordinates(learned_path)
    if learned_count:
        print(f'Loaded {learned_count} learned coordinate(s) from {learned_path.name}.')
    adb = None
    serial = None
    if args.image:
        screenshot_path = args.image.resolve()
        print(f'Using screenshot: {screenshot_path}')
    else:
        adb = find_adb(script_dir)
        serial = choose_device(adb, args.serial)
        print(f'ADB device: {serial}')
    print('Starting OCR (the first run may take a few seconds)...')
    engine = create_ocr_engine(args.lang)
    if args.auto:
        assert adb is not None and serial is not None
        return run_auto_mode(adb, serial, engine, screenshot_path, crop_path, preview_path, args.tap_delay, args.max_rounds, args.map_hint, args.debug, not args.full_ocr, args.timing, learned_path, not args.no_learn, args.one_stage, scenes_dir)
    if not args.image:
        assert adb is not None and serial is not None
        capture_screen(adb, serial, screenshot_path)
        print(f'Screenshot saved: {screenshot_path.name}')
    image = cv2.imread(str(screenshot_path), cv2.IMREAD_COLOR)
    if image is None:
        raise DreamscapeError(f'Unable to open screenshot: {screenshot_path}')
    height, width = image.shape[:2]
    print(f'Screenshot size: {width} x {height}')
    detected_scene_rect = detect_scene_rect(image)
    layout_y_offset = detect_layout_y_offset(image)
    layout_transform = detected_scene_rect or layout_y_offset
    if layout_y_offset:
        print(f'Screen layout calibrated: vertical offset {layout_y_offset:+d}px.')
    hinted_scene = resolve_map_hint(args.map_hint) if args.map_hint else None
    texts, matches, rejected, _, ocr_mode = read_image_targets(image, engine, crop_path, known_items=hinted_scene['items'] if hinted_scene else None, fast_ocr=not args.full_ocr, layout_y_offset=layout_transform, target_rows=2 if hinted_scene and hinted_scene['coop'] else 1)
    print('OCR text:', texts or 'nothing recognised')
    print('Target OCR mode:', ocr_mode)
    if rejected:
        print('Unmatched OCR text:', rejected)
    safe_matches = [match for match in matches if match[2] >= 0.82]
    if len(safe_matches) < 3:
        annotate(image, safe_matches, {}, preview_path, layout_y_offset)
        print(f'Preview saved: {preview_path.name}')
        print('TEST NOT PASSED: fewer than three targets were recognised. Make sure the game is in English and the target buttons are visible.')
        return 2
    stage_number, stage_texts = read_stage_number(image, engine, layout_transform)
    target_names = {item for _, item, _ in safe_matches}
    scene, ignored_stage = select_scene(target_names, stage_number, args.map_hint)
    print('Recognised scene:', scene_label(scene))
    if stage_texts:
        print('Stage OCR:', stage_texts)
    if ignored_stage:
        print('Warning: the stage number did not match the reference and was ignored.')
    print('Matched items:')
    show_matches(safe_matches, width, height, scene['coords'], layout_transform)
    missing = target_names - set(scene['coords'])
    if missing:
        raise DreamscapeError('Scene recognised, but coordinates are not mapped yet for: ' + ', '.join(sorted(missing)))
    annotate(image, safe_matches, scene['coords'], preview_path, layout_transform)
    print(f'Preview saved: {preview_path.name}')
    print('TEST PASSED: scene and three targets found. No taps were sent to the phone.')
    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except DreamscapeError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        raise SystemExit(1)
    except KeyboardInterrupt:
        print('Cancelled.', file=sys.stderr)
        raise SystemExit(130)
