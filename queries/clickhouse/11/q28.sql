select  *
from (select avg(ss_list_price) b1_lp
            ,count(ss_list_price) b1_cnt
            ,count(distinct ss_list_price) b1_cntd
      from store_sales
      where ss_quantity between 0 and 5
        and (ss_list_price between 121 and 121+10 
             or ss_coupon_amt between 17150 and 17150+1000
             or ss_wholesale_cost between 20 and 20+20)) b1,
     (select avg(ss_list_price) b2_lp
            ,count(ss_list_price) b2_cnt
            ,count(distinct ss_list_price) b2_cntd
      from store_sales
      where ss_quantity between 6 and 10
        and (ss_list_price between 116 and 116+10
          or ss_coupon_amt between 9013 and 9013+1000
          or ss_wholesale_cost between 73 and 73+20)) b2,
     (select avg(ss_list_price) b3_lp
            ,count(ss_list_price) b3_cnt
            ,count(distinct ss_list_price) b3_cntd
      from store_sales
      where ss_quantity between 11 and 15
        and (ss_list_price between 41 and 41+10
          or ss_coupon_amt between 570 and 570+1000
          or ss_wholesale_cost between 61 and 61+20)) b3,
     (select avg(ss_list_price) b4_lp
            ,count(ss_list_price) b4_cnt
            ,count(distinct ss_list_price) b4_cntd
      from store_sales
      where ss_quantity between 16 and 20
        and (ss_list_price between 102 and 102+10
          or ss_coupon_amt between 6663 and 6663+1000
          or ss_wholesale_cost between 66 and 66+20)) b4,
     (select avg(ss_list_price) b5_lp
            ,count(ss_list_price) b5_cnt
            ,count(distinct ss_list_price) b5_cntd
      from store_sales
      where ss_quantity between 21 and 25
        and (ss_list_price between 160 and 160+10
          or ss_coupon_amt between 2071 and 2071+1000
          or ss_wholesale_cost between 19 and 19+20)) b5,
     (select avg(ss_list_price) b6_lp
            ,count(ss_list_price) b6_cnt
            ,count(distinct ss_list_price) b6_cntd
      from store_sales
      where ss_quantity between 26 and 30
        and (ss_list_price between 90 and 90+10
          or ss_coupon_amt between 9373 and 9373+1000
          or ss_wholesale_cost between 24 and 24+20)) b6
limit 100
