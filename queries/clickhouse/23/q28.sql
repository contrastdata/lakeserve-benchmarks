select  *
from (select avg(ss_list_price) b1_lp
            ,count(ss_list_price) b1_cnt
            ,count(distinct ss_list_price) b1_cntd
      from store_sales
      where ss_quantity between 0 and 5
        and (ss_list_price between 95 and 95+10 
             or ss_coupon_amt between 1973 and 1973+1000
             or ss_wholesale_cost between 45 and 45+20)) b1,
     (select avg(ss_list_price) b2_lp
            ,count(ss_list_price) b2_cnt
            ,count(distinct ss_list_price) b2_cntd
      from store_sales
      where ss_quantity between 6 and 10
        and (ss_list_price between 72 and 72+10
          or ss_coupon_amt between 3782 and 3782+1000
          or ss_wholesale_cost between 43 and 43+20)) b2,
     (select avg(ss_list_price) b3_lp
            ,count(ss_list_price) b3_cnt
            ,count(distinct ss_list_price) b3_cntd
      from store_sales
      where ss_quantity between 11 and 15
        and (ss_list_price between 23 and 23+10
          or ss_coupon_amt between 14162 and 14162+1000
          or ss_wholesale_cost between 11 and 11+20)) b3,
     (select avg(ss_list_price) b4_lp
            ,count(ss_list_price) b4_cnt
            ,count(distinct ss_list_price) b4_cntd
      from store_sales
      where ss_quantity between 16 and 20
        and (ss_list_price between 35 and 35+10
          or ss_coupon_amt between 6249 and 6249+1000
          or ss_wholesale_cost between 57 and 57+20)) b4,
     (select avg(ss_list_price) b5_lp
            ,count(ss_list_price) b5_cnt
            ,count(distinct ss_list_price) b5_cntd
      from store_sales
      where ss_quantity between 21 and 25
        and (ss_list_price between 114 and 114+10
          or ss_coupon_amt between 7692 and 7692+1000
          or ss_wholesale_cost between 39 and 39+20)) b5,
     (select avg(ss_list_price) b6_lp
            ,count(ss_list_price) b6_cnt
            ,count(distinct ss_list_price) b6_cntd
      from store_sales
      where ss_quantity between 26 and 30
        and (ss_list_price between 44 and 44+10
          or ss_coupon_amt between 16191 and 16191+1000
          or ss_wholesale_cost between 41 and 41+20)) b6
limit 100
