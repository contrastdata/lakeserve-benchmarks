select  *
from (select avg(ss_list_price) b1_lp
            ,count(ss_list_price) b1_cnt
            ,count(distinct ss_list_price) b1_cntd
      from store_sales
      where ss_quantity between 0 and 5
        and (ss_list_price between 71 and 71+10 
             or ss_coupon_amt between 473 and 473+1000
             or ss_wholesale_cost between 56 and 56+20)) b1,
     (select avg(ss_list_price) b2_lp
            ,count(ss_list_price) b2_cnt
            ,count(distinct ss_list_price) b2_cntd
      from store_sales
      where ss_quantity between 6 and 10
        and (ss_list_price between 4 and 4+10
          or ss_coupon_amt between 1470 and 1470+1000
          or ss_wholesale_cost between 3 and 3+20)) b2,
     (select avg(ss_list_price) b3_lp
            ,count(ss_list_price) b3_cnt
            ,count(distinct ss_list_price) b3_cntd
      from store_sales
      where ss_quantity between 11 and 15
        and (ss_list_price between 190 and 190+10
          or ss_coupon_amt between 10438 and 10438+1000
          or ss_wholesale_cost between 44 and 44+20)) b3,
     (select avg(ss_list_price) b4_lp
            ,count(ss_list_price) b4_cnt
            ,count(distinct ss_list_price) b4_cntd
      from store_sales
      where ss_quantity between 16 and 20
        and (ss_list_price between 86 and 86+10
          or ss_coupon_amt between 527 and 527+1000
          or ss_wholesale_cost between 33 and 33+20)) b4,
     (select avg(ss_list_price) b5_lp
            ,count(ss_list_price) b5_cnt
            ,count(distinct ss_list_price) b5_cntd
      from store_sales
      where ss_quantity between 21 and 25
        and (ss_list_price between 63 and 63+10
          or ss_coupon_amt between 8120 and 8120+1000
          or ss_wholesale_cost between 65 and 65+20)) b5,
     (select avg(ss_list_price) b6_lp
            ,count(ss_list_price) b6_cnt
            ,count(distinct ss_list_price) b6_cntd
      from store_sales
      where ss_quantity between 26 and 30
        and (ss_list_price between 159 and 159+10
          or ss_coupon_amt between 5795 and 5795+1000
          or ss_wholesale_cost between 15 and 15+20)) b6
limit 100
