select  *
from (select avg(ss_list_price) b1_lp
            ,count(ss_list_price) b1_cnt
            ,count(distinct ss_list_price) b1_cntd
      from store_sales
      where ss_quantity between 0 and 5
        and (ss_list_price between 131 and 131+10 
             or ss_coupon_amt between 16798 and 16798+1000
             or ss_wholesale_cost between 25 and 25+20)) b1,
     (select avg(ss_list_price) b2_lp
            ,count(ss_list_price) b2_cnt
            ,count(distinct ss_list_price) b2_cntd
      from store_sales
      where ss_quantity between 6 and 10
        and (ss_list_price between 145 and 145+10
          or ss_coupon_amt between 14792 and 14792+1000
          or ss_wholesale_cost between 46 and 46+20)) b2,
     (select avg(ss_list_price) b3_lp
            ,count(ss_list_price) b3_cnt
            ,count(distinct ss_list_price) b3_cntd
      from store_sales
      where ss_quantity between 11 and 15
        and (ss_list_price between 150 and 150+10
          or ss_coupon_amt between 6600 and 6600+1000
          or ss_wholesale_cost between 9 and 9+20)) b3,
     (select avg(ss_list_price) b4_lp
            ,count(ss_list_price) b4_cnt
            ,count(distinct ss_list_price) b4_cntd
      from store_sales
      where ss_quantity between 16 and 20
        and (ss_list_price between 91 and 91+10
          or ss_coupon_amt between 13493 and 13493+1000
          or ss_wholesale_cost between 36 and 36+20)) b4,
     (select avg(ss_list_price) b5_lp
            ,count(ss_list_price) b5_cnt
            ,count(distinct ss_list_price) b5_cntd
      from store_sales
      where ss_quantity between 21 and 25
        and (ss_list_price between 0 and 0+10
          or ss_coupon_amt between 7629 and 7629+1000
          or ss_wholesale_cost between 6 and 6+20)) b5,
     (select avg(ss_list_price) b6_lp
            ,count(ss_list_price) b6_cnt
            ,count(distinct ss_list_price) b6_cntd
      from store_sales
      where ss_quantity between 26 and 30
        and (ss_list_price between 89 and 89+10
          or ss_coupon_amt between 15257 and 15257+1000
          or ss_wholesale_cost between 31 and 31+20)) b6
limit 100
