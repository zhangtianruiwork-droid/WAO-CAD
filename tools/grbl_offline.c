// Offline host stub only. No firmware upload, serial, GPIO, motors, planner or device access.
// Build and link locally against stock Grbl v1.1h gcode.c and nuts_bolts.c.
#include <stdio.h>
#include <ctype.h>
#include "grbl.h"
settings_t settings;
system_t sys;
int32_t sys_position[N_AXIS];
uint8_t settings_read_coord_data(uint8_t id,float *v){memset(v,0,sizeof(float)*N_AXIS);return 1;}
void settings_write_coord_data(uint8_t id,float *v){exit(9);}
void report_status_message(uint8_t code){exit(10);}
void report_feedback_message(uint8_t code){}
void system_convert_array_steps_to_mpos(float *v,int32_t *pos){exit(11);}
void system_flag_wco_change(void){}
void system_set_exec_state_flag(uint8_t mask){}
void protocol_execute_realtime(void){}
void protocol_buffer_synchronize(void){}
void protocol_exec_rt_system(void){}
void spindle_sync(uint8_t mode,float rpm){}
void spindle_set_state(uint8_t mode,float rpm){}
void coolant_sync(uint8_t mode){}
void coolant_set_state(uint8_t mode){}
void mc_dwell(float seconds){}
void mc_arc(float *target,plan_line_data_t *pl,float *p,float *o,float r,uint8_t a,uint8_t b,uint8_t l,uint8_t cw){exit(12);}
uint8_t mc_probe_cycle(float *target,plan_line_data_t *pl,uint8_t flags){exit(13);}
uint8_t jog_execute(plan_line_data_t *p,parser_block_t *b){exit(14);}
static int row,points;
void mc_line(float *target,plan_line_data_t *pl){
    printf("%d,%.9g,%.9g,%.9g,%.9g\n",row,target[0],target[1],target[2],pl->feed_rate);points++;
}
int main(void){
    char line[256];
    sys.state=STATE_CHECK_MODE;
    gc_init();
    while(fgets(line,sizeof line,stdin)){
        row++;
        if(strlen(line)>80)return 2;
        if(line[0]=='(')continue;
        int n=0;
        for(int j=0;line[j];j++){
            unsigned char ch=(unsigned char)line[j];
            if(isspace(ch))continue;
            if(!isupper(ch)&&!isdigit(ch)&&ch!='.'&&ch!='-')return 3;
            line[n++]=ch;
        }
        if(!n)continue;
        line[n]=0;
        int rc=gc_execute_line(line);
        if(rc){fprintf(stderr,"Grbl line %d error %d\n",row,rc);return 4;}
    }
    fprintf(stderr,"Grbl " GRBL_VERSION " parser, %d lines, %d motion calls\n",row,points);
    return points?0:5;
}
