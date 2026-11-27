select  *
from (select avg(ss_list_price) b1_lp
            ,count(ss_list_price) b1_cnt
            ,count(distinct ss_list_price) b1_cntd
      from store_sales
      where ss_quantity between 0 and 5
        and (ss_list_price between 113 and 113+10 
             or ss_coupon_amt between 12643 and 12643+1000
             or ss_wholesale_cost between 13 and 13+20)) b1,
     (select avg(ss_list_price) b2_lp
            ,count(ss_list_price) b2_cnt
            ,count(distinct ss_list_price) b2_cntd
      from store_sales
      where ss_quantity between 6 and 10
        and (ss_list_price between 69 and 69+10
          or ss_coupon_amt between 12136 and 12136+1000
          or ss_wholesale_cost between 22 and 22+20)) b2,
     (select avg(ss_list_price) b3_lp
            ,count(ss_list_price) b3_cnt
            ,count(distinct ss_list_price) b3_cntd
      from store_sales
      where ss_quantity between 11 and 15
        and (ss_list_price between 173 and 173+10
          or ss_coupon_amt between 8080 and 8080+1000
          or ss_wholesale_cost between 38 and 38+20)) b3,
     (select avg(ss_list_price) b4_lp
            ,count(ss_list_price) b4_cnt
            ,count(distinct ss_list_price) b4_cntd
      from store_sales
      where ss_quantity between 16 and 20
        and (ss_list_price between 77 and 77+10
          or ss_coupon_amt between 12954 and 12954+1000
          or ss_wholesale_cost between 30 and 30+20)) b4,
     (select avg(ss_list_price) b5_lp
            ,count(ss_list_price) b5_cnt
            ,count(distinct ss_list_price) b5_cntd
      from store_sales
      where ss_quantity between 21 and 25
        and (ss_list_price between 156 and 156+10
          or ss_coupon_amt between 10593 and 10593+1000
          or ss_wholesale_cost between 80 and 80+20)) b5,
     (select avg(ss_list_price) b6_lp
            ,count(ss_list_price) b6_cnt
            ,count(distinct ss_list_price) b6_cntd
      from store_sales
      where ss_quantity between 26 and 30
        and (ss_list_price between 97 and 97+10
          or ss_coupon_amt between 6109 and 6109+1000
          or ss_wholesale_cost between 43 and 43+20)) b6
limit 100
